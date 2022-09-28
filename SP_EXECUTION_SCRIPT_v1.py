import pandas as pd
import openpyxl,datetime,os,sys,json
import cx_Oracle
import config as cfg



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
    try:
        conn_config["user_config"]["dsn"] = "{host}:{port}/{service}".format(**conn_config["dsn_config"])
        with oracledb.connect(**conn_config["user_config"]) as conn:
            df = pd.read_sql(sql=sql, con=conn)
            return df  
    except Exception as error:
        print("Error while executing sql", error)
        subject = "Error in DB Query Execution"
        body =  "Error in DB Query Execution \n"+error
        status = 'Failed'
        send_email(status,recipent_emails,subject,body)  

def df_ftp(df,ftp_config,file_name):
    ftp = FTP(ftp_config["location"])
    ftp.login(**ftp_config["credentials"])
    ftp.cwd('/')
    buffer = StringIO.StringIO()
    df.to_csv(buffer,compression='gzip',,index = False)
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
def log_update_insert(status,subject,log_details):
    try:
        with conn.cursor() as cursor:
            # create a new variable to hold the value of the
            # OUT parameter
            order_count = cursor.var(int)
            #Execute Write script
            sql = ('insert into '+log_table+'(execution_timestamp, status, subject, log_details) '
                    'values(:execution_timestamp,:status,:subject,:log_details)')
            cursor.execute(sql, [ct, status, subject, log_details])
            return order_count.getvalue()
    except cx_Oracle.Error as error:
        print(error)
        
def send_email(status,emails,subject,body):
    alert_cmd ="""
        mail -s "{subject}" {emails} <<< "{body}"
        """.format(**{"subject":subject,"receiver_mails":emails,"full_body":body})
    print("alert_cmd:"+str(alert_cmd))
    log_table = log_update_insert(status,subject,body)
    result=os.system(alert_cmd)
    
    
def sp_executor(sp_name, sp_arguments,conn):
 
    #execute the stored procedure for the defined arguments 
    
    try:
        # create a connection to the Oracle Database
        sp_arguments = sp_arguments.split(',')
        with conn.cursor() as cursor:
            # create a new variable to hold the value of the
            # OUT parameter
            order_count = cursor.var(int)
            # call the stored procedure
            cursor.callproc(sp_name, sp_arguments)
            return order_count.getvalue()
    except cx_Oracle.Error as error:
        subject = "Error in Executing SP"
        full_body = "Error in Data Pipeline \n" + error
        status = 'Failed'
        send_email(status,recipent_emails,subject,full_body)
 

if __name__ == "__main__":
    try:
        print("\nReading the input file ...")
        #Check the input Arguments if its valid or not
        checkInput(sys.argv[0], 1, 0, len(sys.argv) - 1)
        #Read and Store the Config file in the dictionary config_data
        config_file_name = sys.argv[1]
        config_data = readConfig(config_file_name, 1)
        #store the values of all the reciepents from the config in the variable
        global recipent_emails
        recipent_emails = ','.join((str(n) for n in config_data['EMAIL_RECIPENT']))
        #Fetch The DB Details 
        conn_config = config_data['conn_config']
        conn = oracle_getconnection(conn_config)
        #log table details 
        global log_table
        log_table = config_data['LOG_TABLE']
        log_table = "".join(log_table)
        log_table = str(log_table)
        # Get Current Timestamp for data load in log table 
        global ct
        ct = datetime.datetime.now()
        #FTP Connection config
        ftp_config = config_data["ftp_config"]
        # Fetch the SP Details table name from config 
        task_build_table = config_data['TASK_BUILD_TABLE']
        task_build_table = "".join(task_build_table)
        task_build_table = str(task_build_table)
        #Generate Sql for execution on DB
        task_build_sql = "select * from " +task_build_table
        #Execute sql to get the sp details from task build table
        df_task_builder = oracle_sql_to_df( task_build_sql,conn)
        #sort the values with seq number
        df_task_builder = df_task_builder.sort_values(by = 'seq_nbr',ascending = True)
        #filter the values for is active flag
        df_task_builder = df_task_builder[df_task_builder['is_active']== 'Y']
        #Execute stored procedure in a loop 
        sp_name_completed = []
        sp_copleted_flag  = [] 
        for index,row in df_task_builder.items():
            sp_executor(row['executable_cmd'],row['arg_details'],conn)
            sp_name_completed.append(row['task_name'])
            sp_copleted_flag.append('Y')
        
        #Identify all the SP which is executed
        df_sp_completed_status = pd.DataFrame(list(zip(sp_name_completed,sp_copleted_flag)),
                                             columns = ['task_name','completed_flag']) 
      
        df_downloal_file = pd.merge(left=df_task_builder,right=df_sp_completed_status, how='left', 
                                    left_on='task_name',right_on='task_name')
        df_downloal_file = df_downloal_file[df_downloal_file['completed_flag'] == 'Y']
        #Fetch data from file_delivery table 
        file_delivery_table = config_data['FILE_DELIVERY_TABLE']
        file_delivery_table = "".join(file_delivery_table)
        file_delivery_table = str(file_delivery_table)
        
        file_delivery_sql = "select * from " +file_delivery_table
        df_file_delivery = oracle_sql_to_df( file_delivery_sql,conn)
        
        path_storge = config_data['LOCAL_PATH_STORAGE']
        header = config_data['HEADER_TEXT']
        footer = config_data['FOOTER_TEXT']
        path_storge = "".join(path_storge)
        path_storge = str(path_storge)
        file_copy_name = []
        #iterate and store the values in FTP location
        for inder,row in df_downloal_file.iterrows():
            data_to_zip_sql = "select * from " +row[6] + " " +row[9]
            df = oracle_sql_to_df( data_to_zip_sql,conn)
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
            filter_val = str(row[1])
            path_df = df_file_delivery[df_file_delivery['extract_id'] == filter_val]
            file_name = path_df['output_file_name_template']
            df_ftp(df,ftp_config,file_name)
            file_copy_name.append(file_name)
        
        #Send the completion email 
        subject = "SP Execution Process Completed"
        body =  "Below files are placed in the FTP Location \n"+file_copy_name
        status = 'Completed'
        send_email(status,recipent_emails,subject,body)    
        
         
        if conn:
            conn.close() 
    
    
    except Exception as e:
        subject = "Error in SP Execution Script"
        full_body = "Error in Data Pipeline \n"+ e
        send_email(recipent_emails,subject,full_body)

    
            