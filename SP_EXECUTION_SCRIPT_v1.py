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

#Log DF to Table inports
from sqlalchemy import types, create_engine

#Oracle sql to df imports
import oracledb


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

def df_ftp(df,ftp_config,file_name):
    ftp = FTP(ftp_config["location"])
    ftp.login(**ftp_config["credentials"])
    ftp.cwd('/')
    buffer = StringIO.StringIO()
    df.to_csv(buffer,compression='gzip',index = False)
    text = buffer.getvalue()
    bio = io.BytesIO(str.encode(text))
    ftp.storbinary(file_name, bio)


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
        sql = ('insert into '+config_data['LOG_TABLE']+'(TASK_ID,EXTRACT_ID,count,execution_start_timestamp,execution_end_timestamp,execution_duration,status ,sp_name,details) '
                'values(:TASK_ID,:EXTRACT_ID,:count,:execution_start_timestamp,:execution_end_timestamp,:execution_duration,:status ,:sp_name,:details)')
        cursor.execute(sql, log_info)
        return order_count.getvalue()

        
def send_email(emails,subject,body):
    alert_cmd ="""
        mail -s "{subject}" {emails} <<< "{body}"
        """.format(**{"subject":subject,"receiver_mails":emails,"full_body":body})
    print("alert_cmd:"+str(alert_cmd))
    result=os.system(alert_cmd)
    
    
def sp_executor(data):
 
    #execute the stored procedure for the defined arguments 
    
    strt = time.time() 
    df_task_builder = data[0]
    row_count = ""
    try:
        # create a connection to the Oracle Database
        conn_config = config_data['conn_config']

        file_delivery_table = config_data['FILE_DELIVERY_TABLE']
        file_delivery_sql = "select * from " +file_delivery_table +" where extract_id in ("+str(row["EXTRACT_ID"])+");"
        delivery_df = oracle_sql_to_df( file_delivery_sql,conn_config)
        
        sp_arguments = df_task_builder["arg_details"]
        sp_arguments = sp_arguments.split(',')

        sp_name = df_task_builder["executable_cmd"]
        
        header = config_data['HEADER_TEXT']
        footer = config_data['FOOTER_TEXT']

        file_copy_name = []
        row = df_task_builder

        conn = oracle_getconnection(conn_config)
        cursor = conn.cursor()
        cursor.callproc(sp_name, sp_arguments)
        result = cursor.fetchone()[0].lower()
        error_list = config_data['error_keywords']
        for er in error_list:
            if result.find(er)!= -1:
                print("Error in executing the Procedure , Error Message: "+result)
                e = "Error in executing the Procedure DAILY_CLAWBACK_PROC , Error Message: "+result
                raise Exception(e)

        print ("Procedure DAILY_CLAWBACK_PROC Exeuction Successfully Completed")
        conn.commit()
        cursor.close()
        conn.close()

        data_to_zip_sql = "select * from " +row["TARGET_TABLE"] + " " +row["GLOBAL_FILTER"]
        df = oracle_sql_to_df( data_to_zip_sql,conn_config)
        row_count = len(df)
        lis_columns = list(df.columns.values)
        len_columns = len(lis_columns)
        obj_head = {}
        for i in range(len_columns):
            obj_head['h'+str(i+1)] = [header]   
        head_row = pd.DataFrame(obj_head, index =[0] )
        head_row.columns = lis_columns
        df = pd.concat([head_row, df[:]]).reset_index(drop = True)

        obj_f = {}
        for i in range(len_columns):
            obj_f['f'+str(i+1)] = [footer]
            
        end_row = pd.DataFrame(obj_f, index =[0] )
        end_row.columns = lis_columns
        df = df.append(end_row, ignore_index = True)
        
        file_name = delivery_df['OUTPUT_FILE_NAME_TEMPLATE']
        df_ftp(df,ftp_config,file_name)
        file_copy_name.append(file_name)

        ent = time.time()
        exec_time = ent-strt
        status = "PASS"
        subject = "Execution complete for "+df_task_builder["executable_cmd"]
        full_body = "Execution complete in "+str(exec_time) + " seconds "
        log_info = []
        log_info.append(df_task_builder["TASK_ID"])
        log_info.append(df_task_builder["EXTRACT_ID"])
        log_info.append(row_count)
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
        log_info.append(row_count)
        log_info.append(strt)
        log_info.append(ent)
        log_info.append(exec_time)
        log_info.append(status)
        log_info.append(df_task_builder["executable_cmd"])
        log_info.append(e)
        log_update_insert(log_info,config_data['conn_config'])
        config_data["EXTRACT_FILE_DELIVERY"]
        send_email(delivery_df["NOTIFICATION_CONTACT"],subject,full_body)


if __name__ == "__main__":
    try:
        print("\nReading the input file ...")
        #Check the input Arguments if its valid or not
        checkInput(sys.argv[0], 1, 0, len(sys.argv) - 1)
        #Read and Store the Config file in the dictionary config_data
        config_file_name = sys.argv[1]
        global config_data
        config_data = readConfig(config_file_name, 1)
        
        output_dir=config_data["output_dir"]+"\Log_" + datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')+ "\\"
        os.mkdir(output_dir)
        

        #Fetch The DB connection Details 
        conn_config = config_data['conn_config']
        conn = oracle_getconnection(conn_config)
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
         
        propool = multiprocessing.Pool(processes = config_data["cores"])
        calco = propool.starmap(sp_executor, zip(df_task_builder.to_dict('records')))
        propool.terminate()
        ent = time.time()
        print(f"Multiprocessing Time: {ent-strt}") 

        if conn:
            conn.close() 
    
    
    except Exception as e:
        subject = "Error in SP Execution Data Pipeline"
        full_body = "Error in Data Pipeline \n"+ e
        with open(output_dir+"log.txt", 'a+') as f:     
            f.write('%s\n' %e)
        send_email(recipent_emails,subject,full_body)
        print(e)

    
            