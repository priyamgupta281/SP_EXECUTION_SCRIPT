from logging import raiseExceptions
import pandas as pd
import openpyxl,datetime,os,sys,json
import cx_Oracle
import config as cfg
import multiprocessing
import time

# FTP Imports
from ftplib import *
from io import StringIO
import io
import string
import gnupg
import random

#Log DF to Table inports
from sqlalchemy import types, create_engine

#Oracle sql to df imports
import oracledb

#This function is used to establish a connection with the Oracle database 
#Connection details has to be configured in the Config file
def oracle_getconnection(conn_config):
    #tnsnames.ora        File  to fetch service name required for dsn creation
    conn_config["user_config"]["dsn"] = cx_Oracle.makedsn(**conn_config["dsn_config"])    #'Host Name', 'Port Number', service_name='Service Name'
    conn = cx_Oracle.connect(**conn_config["user_config"])      #user=r'User Name', password='Personal Password', dsn=dsn_tns
    return conn


# Get output of a SQL Query in the form of DataFrame
def oracle_sql_to_df(sql,conn_config):
    conn_config["user_config"]["dsn"] = "{host}:{port}/{service}".format(**conn_config["dsn_config"])
    with oracledb.connect(**conn_config["user_config"]) as conn:
        df = pd.read_sql(sql=sql, con=conn)
        return df  

#This function pushed the dataframe data to the FTP location
#The gpg encryption is also performed in this function 
#Connectivity details of GPG and FTP has to placed in the Config File
def df_ftp(df,ftp_config,file_name):
    ftp = FTP(ftp_config["location"])
    ftp.login(**ftp_config["credentials"])
    ftp.cwd('/')
    path = ftp_config['csv_location']
    buffer = StringIO.StringIO()
    filename = ''.join(random.choices(string.ascii_lowercase, k=6)) + ".csv.gzip"
    df.to_csv(path+filename,compression='gzip',index = False)
    df.to_csv(buffer,compression='gzip',index = False)
    text = buffer.getvalue()
    gpg = gnupg.GPG(gnupghome=ftp_config["pgp_config"]["gnupghome"])
    bio = io.BytesIO(str.encode(text))
    gpg.encoding = 'utf-8'
    stream = open(path+filename, 'rb')
    fp = gpg.list_keys(True).fingerprints[0]
    status = gpg.encrypt_file(stream, recipients=ftp_config["pgp_config"]["recipients"],sign=fp,passphrase =ftp_config["pgp_config"]["passphrase"])
    #alice's passphrase
    # FTP encrypted file
    fp = open(path+filename+'.gpg','rb') # file to send
    ftp.storbinary(filename+'.gpg', fp) # Send the file
    ftp.storbinary(file_name, bio)
    fp.close() # Close file and FTP
    ftp.quit()
    # Remove encrypted file
    os.system('rm -rf '+path+filename+'.gpg')


#def log_df_to_table(df,conn_config):
    #conn_config["user_config"]["dsn"] = cx_Oracle.makedsn(**conn_config["dsn_config"])
    #engine = create_engine('oracle+cx_oracle://{user}:{password}@{dsn}'.format(**conn_config["user_config"]))
    #dtyp = {c:types.VARCHAR(df[c].str.len().max())
        #for c in df.columns[df.dtypes == 'object'].tolist()}

    #df.to_sql('table_name', con=engine,if_exists='append',index=False,dtype=dtyp,chunksize=2000,method='multi')
    

#The Function checks if the correct input to the argument is passed during code execution
def checkInput(script_name, required_count, optional_count, given_count):
    if given_count >= required_count and given_count <= (required_count + optional_count):
        print("\nScript parameter for " + script_name + " = " + str(sys.argv[1:]))
    else:
        print("\nInput Argument parameter is not valid")
        sys.exit(1)

# This function reads the config file and stores the values in the conf_dict variable 
def readConfig(config_file_name, exit_code):
    if os.path.exists(config_file_name):
        print("\nConfig file " + config_file_name + " exists.")
        # Opening JSON file
        f = open(config_file_name)
        # returns JSON object as 
        # Create a dictionary conf_dict that stores all the values from the JSON
        conf_dict = json.load(f)
        # Closing the Json file
        f.close()
        return conf_dict
    else:
        print("\nconfig file " + config_file_name + " does not exist.")
        if exit_code == 1:
            sys.exit(1)  
            
#This function is used to log entry in the DB table 
def log_update_insert(log_info,conn_config):
    conn = oracle_getconnection(conn_config)
    with conn.cursor() as cursor:
        # create a new variable to hold the value of the
        # OUT parameter
        order_count = cursor.var(int)
        global config_data
        #Execute Write script
        sql = ('insert into '+config_data['LOG_TABLE']+'(TASK_ID,EXTRACT_ID,execution_start_timestamp,execution_end_timestamp,execution_duration,status ,sp_name,details) '
                'values(:TASK_ID,:EXTRACT_ID,:execution_start_timestamp,:execution_end_timestamp,:execution_duration,:status ,:sp_name,:details)')
        cursor.execute(sql, log_info)
        return order_count.getvalue()

#Email is sent using this function        
def send_email(emails,subject,body):
    alert_cmd ="""
        mail -s "{subject}" {emails} <<< "{body}"
        """.format(**{"subject":subject,"receiver_mails":emails,"full_body":body})
    print("alert_cmd:"+str(alert_cmd))
    result=os.system(alert_cmd)
    
#This function execute the stored procedure for the defined arguments    
def sp_executor(data):
rt = time.time() 
    df_task_builder = data[0]
    try:
        # create a connection to the Oracle Database
        conn_config = config_data['conn_config']
        #Identify the file delivery table from config tabel
        file_delivery_table = config_data['FILE_DELIVERY_TABLE']
        # Generate the SQL to extract data from data frame
        file_delivery_sql = "select * from " +file_delivery_table +" where extract_id in ("+str(row["EXTRACT_ID"])+");"
        #Pass the SQL to the function and get the output of the table in the dataframe
        delivery_df = oracle_sql_to_df( file_delivery_sql,conn_config)
        
        #From the Table get the arguments and store all the argumenets in a list which has to be used in the stored procedure execution
        sp_arguments = df_task_builder["arg_details"]
        sp_arguments = sp_arguments.split(',')
        #Fetch the Stored Procedure name for execution 
        sp_name = df_task_builder["executable_cmd"]
        
        
        file_copy_name = []
        row = df_task_builder
        
        
        #Establish the Oracle connection
        conn = oracle_getconnection(conn_config)
        cursor = conn.cursor()
        #Call the Stored Procedure 
        cursor.callproc(sp_name, sp_arguments)
        result = cursor.fetchone()[0].lower()
        # Get the error keywords from the config file
        error_list = config_data['error_keywords']
        #Check if there is any error while executing the stored procedure
        for er in error_list:
            if result.find(er)!= -1:
                print("Error in executing the Procedure , Error Message: "+result)
                e = "Error in executing the Procedure , Error Message: "+result
                raise Exception(e)

        print ("Procedure Exeuction Successfully Completed")
        conn.commit()
        cursor.close()
        conn.close()
        #Once the stored procedure is executed fetch the data from database in dataframe which is to be sent to FTP
        data_to_zip_sql = "select * from " +row["TARGET_TABLE"] + " " +row["GLOBAL_FILTER"]
        df = oracle_sql_to_df( data_to_zip_sql,conn_config)
        
        #fetch the Header and Footer from the header Footer table
        header_sql = = "select * from " config_data['HEADER_FOOTER_TABLE'] 
        df_header_fotter = oracle_sql_to_df(header_sql,conn)
        
        #Extract Id is the unique identifer for every execution
        ex_id = str(row["EXTRACT_ID"])
        df_header_footer = df_header_footer[df_header_footer['EXTRACT_ID'] == ex_id]
        df_header_footer = df_header_footer.sort_values(by = 'SEQ_NBR',ascending = True)

        df_header = df_header_footer[df_header_footer['COLUMN_TYPE'] == 'H']
        df_footer = df_header_footer[df_header_footer['COLUMN_TYPE'] == 'F']

        header_list = df_header['DERIVATION'].tolist() 
        footer_list = df_footer['DERIVATION'].tolist() 

        head_row = pd.DataFrame(header_list)
        head_row=head_row.transpose()

        end_row = pd.DataFrame(footer_list)
        end_row=end_row.transpose()
        #Add Header to the top row of the dataframe and footer to the bottom of the dataframe
        df = pd.concat([head_row, df[:]]).reset_index(drop = True)
        df = df.append(end_row, ignore_index = True)

        #Fetch the output file name that has to be placed in the FTP
        file_name = delivery_df['OUTPUT_FILE_NAME_TEMPLATE']
        #Call the FTP function to place the dataframe in FTP
        df_ftp(df,ftp_config,file_name)
        file_copy_name.append(file_name)
        
        #Log Entry in the DB table for sucessful execution
        ent = time.time()
        exec_time = ent-strt
        status = "PASS"
        subject = "Execution complete for "+df_task_builder["executable_cmd"]
        full_body = "Execution complete in "+str(exec_time) + " seconds "
        log_info = []
        log_info.append(df_task_builder["TASK_ID"])
        log_info.append(df_task_builder["EXTRACT_ID"])
        log_info.append(strt)
        log_info.append(ent)
        log_info.append(exec_time)
        log_info.append(status)
        log_info.append(df_task_builder["executable_cmd"])
        log_info.append(subject)
        log_update_insert(log_info,config_data['conn_config'])
        send_email(delivery_df["NOTIFICATION_CONTACT"],subject,full_body)
    except Exception as e:
        subject = "Error in Executing SP "+df_task_builder["executable_cmd"]
        full_body = "Error in Data Pipeline \n" + e
        status = 'FAILED'
        ent = time.time()
        exec_time = ent-strt

        log_info = []
        log_info.append(df_task_builder["TASK_ID"])
        log_info.append(df_task_builder["EXTRACT_ID"])
        log_info.append(strt)
        log_info.append(ent)
        log_info.append(exec_time)
        log_info.append(status)
        log_info.append(df_task_builder["executable_cmd"])
        log_info.append(e)
        log_update_insert(log_info,config_data['conn_config'])
        config_data["EXTRACT_FILE_DELIVERY"]
        send_email(delivery_df["NOTIFICATION_CONTACT"],subject,full_body)
 
#The main function is as below 
if __name__ == "__main__":
    try:
        print("\nReading the input file ...")
        #Check the input Arguments if its valid or not
        checkInput(sys.argv[0], 1, 0, len(sys.argv) - 1)
        #Read and Store the Config file in the dictionary config_data
        config_file_name = sys.argv[1]
        global config_data
        config_data = readConfig(config_file_name, 1)

        #Fetch The DB connection Details 
        conn_config = config_data['conn_config']
        conn = oracle_getconnection(conn_config)
        
        #log table details 
        global log_table
        log_table = config_data['LOG_TABLE']
        
        global recipent_emails
        recipent_emails = ','.join((str(n) for n in config_data['EMAIL_RECIPENT']))
        
        # Get Current Timestamp for data load in log table 
        global ct
        ct = datetime.datetime.now()
        #FTP Connection config
        ftp_config = config_data["ftp_config"]
        # Fetch the SP Details table name from config 
        task_build_table = config_data['TASK_BUILD_TABLE']

        #Generate Sql for execution on DB
        task_build_sql = "select * from " +task_build_table
        #Execute sql to get the sp details from task build table
        df_task_builder = oracle_sql_to_df( task_build_sql,conn)
        #sort the values with seq number
        df_task_builder = df_task_builder.sort_values(by = 'seq_nbr',ascending = True)
        #filter the values for is active flag
        df_task_builder = df_task_builder[df_task_builder['is_active']== 'Y']
        #Execute stored procedure in a loop 
        strt = time.time() 
        #Execute the stored procedure in Multiprocessing  
        propool = multiprocessing.Pool(processes = config_data["cores"])
        calco = propool.starmap(sp_executor, zip(df_task_builder.to_dict('records')))
        propool.terminate()
        ent = time.time()
        print(f"Multiprocessing Time: {ent-strt}") 

        path_storge = config_data['LOCAL_PATH_STORAGE']
        

        if conn:
            conn.close() 
    
    
    except Exception as e:
        subject = "Error in SP Execution Data Pipeline"
        full_body = "Error in Data Pipeline \n"+ e
        send_email(recipent_emails,subject,full_body)
        print(e)

    
            