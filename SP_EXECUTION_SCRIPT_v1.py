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
        with cx_Oracle.connect(cfg.username,
                            cfg.password,
                            cfg.dsn,
                            encoding=cfg.encoding) as connection:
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
        # Create a dictionary sp_details_dic with the stored procedure name and arguments fetched from the config file
        sp_details_dic = config_data['SP_LIST']
        sp_output = []
        # Call the stored procedure for all the stored procedures present in the config file
        for key,value in sp_details_dic.items():
            out = sp_execution(key,value)
            sp_output.append(out)
        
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

    
            