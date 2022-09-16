#   SP Executor

## Setup
---------------------------------------------------------------------------------------------------------------------------------
### Prerequisites: 

    pip install -r requirements.txt

### Running the Executor:

    Python  path_to_executor_file.py  path_to_executor_argument.json

---------------------------------------------------------------------------------------------------------------------------------
##  Details:

The Executor works in the following way:
 * Checks the presence of system argument
 * Picks up config_file_name from the arguments provided to the py file via command
 * Reads config data into config_data
 * Loops through the SP entries and respective arguments
 * If any of the SP Execution Breaks, sends out alert email with error to the emails from Config file
 * If all goes well. Sends a success notification email to users from the config file and logs the execution into a log file

---------------------------------------------------------------------------------------------------------------------------------
## Sample Config:

    {
        "EMAIL_RECIPENT": ["abc@gmail.com", "pqr@gmail.com"],
        "SP_LIST": {
            "SP_1": ["SP_1_arg1", "SP_1_arg_2"],
            "SP_2": ["SP_2_arg1", "SP_2_arg_2", "SP_2_arg_3"]
        }
    }

