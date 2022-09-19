import pandas as pd
import openpyxl,datetime,os,sys,json
import cx_Oracle
import config as cfg
 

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
        if exit_script == 1:
            sys.exit(1)       


def sp_execution(sp_name, sp_arguments):
 
    #execute the stored procedure for the defined arguments 
    
    try:
        # create a connection to the Oracle Database
        sp_arguments = sp_arguments.split(',')
        with cx_Oracle.connect(db_user,
                            db_pwd,
                            db_dsn) as connection:
            # create a new cursor
            with connection.cursor() as cursor:
                # create a new variable to hold the value of the
                # OUT parameter
                order_count = cursor.var(int)
                # call the stored procedure
                cursor.callproc(sp_name,
                                sp_arguments)
                return order_count.getvalue()
    except cx_Oracle.Error as error:
        subject = "Error in Executing SP"
        full_body = error
        receiver_mails = recipent_emails
        alert_cmd ="""
        mail -s "{subject}" {receiver_mails} <<< "Error in Data Pipeline \n {full_body}"
        """.format(**{"subject":subject,"receiver_mails":receiver_mails,"full_body":full_body})
        print("alert_cmd:"+str(alert_cmd))
        #result=os.system(alert_cmd)
    finally:
        # closing database connection.
        connection.close()
        cursor.close()
        print("DB connection is closed")
     

def execute_query(table_name,condition):
 
    #execute the stored procedure for the defined arguments 
    
    try:
        # create a connection to the Oracle Database
        con = cx_Oracle.connect(db_config.db_user, db_config.db_pwd, db_config.db_dsn)
        cur = con.cursor()
        cur.execute("select * from " +table_name+" " +condition )
        res = cur.fetchall()
        return res       
    except cx_Oracle.Error as error
        print("Error while executing sql", error)
        subject = "Error in DB Query Execution"
        full_body = error
        receiver_mails = recipent_emails
        alert_cmd ="""
        mail -s "{subject}" {receiver_mails} <<< "Error in DB Query Execution \n {full_body}"
        """.format(**{"subject":subject,"receiver_mails":receiver_mails,"full_body":full_body})
        print("alert_cmd:"+str(alert_cmd))
        #result=os.system(alert_cmd)
    finally:
    if con:
        con.close()    

if __name__ == "__main__":
    try:
        print("\nReading the input file ...")
        #Check the input Arguments if its valid or not
        checkInput(sys.argv[0], 1, 0, len(sys.argv) - 1)
        #Read and Store the Config file in the dictionary config_data
        config_file_name = sys.argv[1]
        config_data = readConfig(config_file_name, 1)
        #store the values of all the reciepents from the config in the variable
        recipent_emails = ','.join((str(n) for n in config_data['EMAIL_RECIPENT']))
        #Fetch The DB Details 
        db_user = config_data['DB_USER']
        db_user = "".join(db_user)
        db_user = str(db_user)
        
        db_pwd = config_data['DB_PWD']
        db_pwd = "".join(db_pwd)
        db_pwd = str(db_pwd)
        
        db_host = config_data['DB_HOST']
        db_host = "".join(db_host)
        db_host = str(db_host)
        
        db_port = config_data['DB_PORT']
        db_port = "".join(db_port)
        db_port = str(db_port)
        
        db_name = config_data['DB_NAME']
        db_name = "".join(db_name)
        db_name = str(db_name)
        
        db_dsn = config_data['DB_DSN']
        db_dsn = "".join(db_dsn)
        db_dsn = str(db_dsn)

        # Fetch the SP Details table name from config 
        task_build_table = config_data['TASK_BUILD_TABLE']
        task_build_table = "".join(task_build_table)
        task_build_table = str(task_build_table)
        
        records = execute_query(task_build_table,'')
        
        #Create dataframe for task builder table
        task_build_task_id = []
        task_build_extract_id = []
        task_build_task_name = []
        task_build_task_type = []
        task_build_seq_nbr = []
        task_build_schema_name = []
        task_build_target_table = []
        task_build_executable_cmd = []
        task_build_arg_details = []
        task_build_global_filter = []
        task_build_is_active = []
        for row in records:
            task_build_task_id.append(row[0])
            task_build_extract_id.append(row[1])
            task_build_task_name.append(row[2])
            task_build_task_type.append(row[3])
            task_build_seq_nbr.append(row[4])
            task_build_schema_name.append(row[5])
            task_build_target_table.append(row[6])
            task_build_executable_cmd.append(row[7])
            task_build_arg_details.append(row[8])
            task_build_global_filter.append(row[9])
            task_build_is_active.append(row[10])
            
        df_task_builder = pd.DataFrame(list(zip(task_build_task_id,task_build_extract_id,task_build_task_name,task_build_task_type,
                                               task_build_seq_nbr,task_build_schema_name,task_build_target_table,task_build_executable_cmd,
                                               task_build_arg_details,task_build_global_filter,task_build_is_active))
                                       ,columns = ['task_id','extract_id','task_name','task_type','seq_nbr','schema_name','target_table',
                                                  'executable_cmd','arg_details','global_filter','is_active'])
   
        df_task_builder = df_task_builder.sort_values(by = 'seq_nbr',ascending = True)
        df_task_builder = df_task_builder[df_task_builder['is_active']== 'Y']
        
        sp_name_completed = []
        sp_copleted_flag  = [] 
        for index,row in df_task_builder.items():
            sp_execution(row['executable_cmd'],row['arg_details'])
            sp_name_completed.append(row['task_name'])
            sp_copleted_flag.append('Y')
        df_sp_completed_status = pd.DataFrame(list(zip(sp_name_completed,sp_copleted_flag)),
                                             columns = ['task_name','completed_flag']) 
        df_downloal_file = pd.merge(left=df_task_builder,right=df_sp_completed_status, how='left', 
                                    left_on='task_name',right_on='task_name')
        df_downloal_file = df_downloal_file[df_downloal_file['completed_flag'] == 'Y']
        file_delivery_table = config_data['FILE_DELIVERY_TABLE']
        file_delivery_table = "".join(file_delivery_table)
        file_delivery_table = str(file_delivery_table)
        
        file_delivery = query_execution(file_delivery_table,'')
        file_id_list = []
        extract_id_list= []
        output_file_name_template_list= []
        file_type_list= []
        file_encoding_list= []
        encryption_type_list= []
        compression_type_list= []
        delimiter_list= []
        delivery_protocol_list= []
        run_frequency_list= []
        run_trigger_list= []
        server_name_list= []
        endpoint_list= []
        port_list= []
        folder_loc_list= []
        config_paramaters_list= []
        notification_contact_list= []
        is_active_list= []
        create_ts_list= []
        update_ts_list= []

        for row in file_delivery:
            file_id_list.append(row[0])
            extract_id_list.append(row[1])
            output_file_name_template_list.append(row[2])
            file_type_list.append(row[3])
            file_encoding_list.append(row[4])
            encryption_type_list.append(row[5])
            compression_type_list.append(row[6])
            delimiter_list.append(row[7])
            delivery_protocol_list.append(row[8])
            run_frequency_list.append(row[9])
            run_trigger_list.append(row[10])
            server_name_list.append(row[11])
            endpoint_list.append(row[12])
            port_list.append(row[13])
            folder_loc_list.append(row[14])
            config_paramaters_list.append(row[15])
            notification_contact_list.append(row[16])
            is_active_list.append(row[17])
            create_ts_list.append(row[18])
            update_ts_list.append(row[19])

        df_file_delivery = pd.DataFrame(list(zip(file_id_list,extract_id_list,output_file_name_template_list,file_type_list,
                                                    file_encoding_list,encryption_type_list,compression_type_list,delimiter_list,
                                                    delivery_protocol_list,run_frequency_list,run_trigger_list,server_name_list,
                                                    endpoint_list,port_list,folder_loc_list,config_paramaters_list,notification_contact_list,
                                                    is_active_list,create_ts_list,update_ts_list,))
                                        ,columns = ['file_id','extract_id','output_file_name_template','file_type','file_encoding',
                                                       'encryption_type','compression_type','delimiter','delivery_protocol',
                                                       'run_frequency','run_trigger','server_name','endpoint','port','folder_loc',
                                                       'config_paramaters','notification_contact','is_active','create_ts','update_ts',])
           
        path_storge = config_data['LOCAL_PATH_STORAGE']
        path_storge = "".join(path_storge)
        path_storge = str(path_storge)
        for inder,row in df_downloal_file.iterrows():
            data_to_zip = query_execution(row[6],row[9])
            df = pd.DataFrame(zip(data_to_zip))
            filter_val = str(row[1])
            path_df = df_file_delivery[df_file_delivery['extract_id'] == filter_val]
            path = path_df['output_file_name_template']
            path = path_storge+path
            df.to_pickle(path)
            print(path)

            
        #query the db with updated table download where downlaod task.gz 
        
        #download FTP server pe push
        # success email - database entry log in log table  
        # email notification     
        #DB creds azure valut pull db creds    
        
        #Sucess Email Code 
        #subject = "SP Execution Script Executed Sucessfully"
        #full_body = 'SP Execution sucessfully completed'
        #receiver_mails = recipent_emails
        #alert_cmd ="""
        #mail -s "{subject}" {receiver_mails} <<< "Error in Data Pipeline \n {full_body}"
        #""".format(**{"subject":subject,"receiver_mails":receiver_mails,"full_body":full_body})
        #print("alert_cmd:"+str(alert_cmd))
        #result=os.system(alert_cmd)    
    
    
    except Exception as e:
    subject = "Error in SP Execution Script"
    full_body = e
    receiver_mails = recipent_emails
    alert_cmd ="""
    mail -s "{subject}" {receiver_mails} <<< "Error in Data Pipeline \n {full_body}"
    """.format(**{"subject":subject,"receiver_mails":receiver_mails,"full_body":full_body})
    print("alert_cmd:"+str(alert_cmd))
    #result=os.system(alert_cmd)

    
            