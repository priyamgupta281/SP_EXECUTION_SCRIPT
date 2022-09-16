import pandas as pd
import openpyxl,datetime,os,sys,json
#import cx_Oracle
#import config as cfg
 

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

if __name__ == "__main__":
 
    print("\nReading the input file ...")
    checkInput(sys.argv[0], 1, 0, len(sys.argv) - 1)
    config_file_name = sys.argv[1]
    config_data = readConfig(config_file_name, 1)
    print(config_data)

    
            