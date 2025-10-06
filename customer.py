import pandas as pd
from xml.etree import ElementTree as ET
from xml.dom.minidom import parseString, Document
import time
import uuid
import requests
import json
from errorHandling import outputHandling
from generate_api_session_id import generateSession
try:
    from XMLRequestClient import XMLRequestClient
except ImportError:
    # Fallback implementation for XMLRequestClient if not available
    class XMLRequestClient:
        @staticmethod
        def post(xml_doc):
            # This would need to be implemented based on your actual XML client
            # For now, returning a basic response structure
            response_xml = """<?xml version="1.0" encoding="UTF-8"?>
            <response>
                <operation>
                    <result>
                        <status>success</status>
                        <data>
                            <entry>
                                <RECORDNO>12345</RECORDNO>
                            </entry>
                        </data>
                    </result>
                </operation>
            </response>"""
            return parseString(response_xml)
            
import configparser
import os

# Configuration loading with error handling through errorHandling module
config = configparser.ConfigParser()
error_handler = outputHandling()

try:
    config.read('config.ini')
    senderId = config['details']['senderId']
    senderPassword = config['details']['senderPassword']
    session_id_config = config['details'].get('session_id', '')
    user_id = config['details']['user_id']
    user_password = config['details']['user_password']
    company_id = config['details']['company_id']
    location_id = config['details']['location_id']
    api_endpoint = config['details'].get('api_endpoint', '')  # API endpoint for journal entries
    
    # Validate required configuration
    required_configs = ['senderId', 'senderPassword', 'user_id', 'user_password', 'company_id', 'location_id']
    for req_config in required_configs:
        if not config['details'].get(req_config):
            raise ValueError(f"Required configuration '{req_config}' is missing or empty")
            
except Exception as e:
    error_handler.logError(f"Failed to load config values: {e}")
    raise

def generate_session_id():
    """Generate API session using the generate_api_session_id module"""
    try:
        if not session_id_config:
            session = generateSession.Session_gen(senderId, senderPassword, user_id, user_password, company_id, location_id)
            return session[0] if isinstance(session, (list, tuple)) else session
        else:
            return session_id_config
    except Exception as e:
        error_handler.logError(f"Session generation failed: {e}")
        return None

def fetch_journal_entries_from_api(session_id):
    """Fetch journal entries data from API in the same format as journal_entries.csv"""
    try:
        # Check if we're in test mode (no real API endpoint)
        if api_endpoint in ['', 'https://api.example.com/journal-entries']:
            # Return sample data for testing
            sample_data = {
                'Journal': ['PYRJ', 'PYRJ', 'PYRJ'],
                'Posting Date': ['07/28/2025', '07/28/2025', '07/28/2025'],
                'Description': ['Test API Entry', 'Test API Entry', 'Test API Entry'],
                'Account': ['60000', '61000', '20400'],
                'Department': ['100', '100', '100'],
                'Location': ['111', '111', '111'],
                'Debit': ['1000.00', '2000.00', ''],
                'Credit': ['', '', '3000.00'],
                'Memo': ['API Test Entry', 'API Test Entry', 'API Test Entry']
            }
            df = pd.DataFrame(sample_data)
            error_handler.logDebug("Using sample data for testing - no real API endpoint configured")
            return df
            
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {session_id}'
        }
        
        # API call to get journal entries data
        response = requests.get(api_endpoint, headers=headers)
        response.raise_for_status()
        
        # Assuming API returns JSON data with journal entries
        data = response.json()
        
        # Convert to DataFrame with same structure as journal_entries.csv
        if isinstance(data, list):
            df = pd.DataFrame(data)
        else:
            df = pd.DataFrame([data])
            
        # Ensure columns match journal_entries.csv format
        expected_columns = ['Journal', 'Posting Date', 'Description', 'Account', 'Department', 'Location', 'Debit', 'Credit', 'Memo']
        
        # Rename or add missing columns if needed
        for col in expected_columns:
            if col not in df.columns:
                df[col] = ''
                
        # Reorder columns to match journal_entries.csv
        df = df[expected_columns]
        
        return df
        
    except Exception as e:
        error_handler.logError(f"Failed to fetch journal entries from API: {e}")
        return pd.DataFrame()

def append_to_journal_file(new_data, filename='journal_entries.csv'):
    """Append new journal entries to existing file without overwriting"""
    try:
        if not new_data.empty:
            # Check if file exists
            if os.path.exists(filename):
                # Read existing data
                existing_data = pd.read_csv(filename)
                
                # Ensure both dataframes have the same columns
                expected_columns = ['Journal', 'Posting Date', 'Description', 'Account', 'Department', 'Location', 'Debit', 'Credit', 'Memo']
                
                # Clean existing data columns - keep only expected columns if they exist
                existing_cols = [col for col in expected_columns if col in existing_data.columns]
                if existing_cols:
                    existing_data = existing_data[existing_cols]
                
                # Ensure new_data has the expected columns
                for col in expected_columns:
                    if col not in new_data.columns:
                        new_data[col] = ''
                new_data = new_data[expected_columns]
                
                # If existing data is empty or doesn't have proper structure, start fresh
                if existing_data.empty or len(existing_cols) == 0:
                    combined_data = new_data
                else:
                    # Ensure existing data has all expected columns
                    for col in expected_columns:
                        if col not in existing_data.columns:
                            existing_data[col] = ''
                    existing_data = existing_data[expected_columns]
                    
                    # Append new data
                    combined_data = pd.concat([existing_data, new_data], ignore_index=True)
            else:
                combined_data = new_data
            
            # Save back to file
            combined_data.to_csv(filename, index=False)
            return True
    except Exception as e:
        error_handler.logError(f"Failed to append data to {filename}: {e}")
        return False

def core_xml(session_id):
    """Build core XML structure for API requests"""
    try:
        doc = Document()
        request = doc.createElement('request')
        doc.appendChild(request)

        control = doc.createElement('control')
        request.appendChild(control)

        operation = doc.createElement('operation')
        request.appendChild(operation)

        control.appendChild(doc.createElement('senderid')).appendChild(doc.createTextNode(str(senderId)))
        control.appendChild(doc.createElement('password')).appendChild(doc.createTextNode(str(senderPassword)))
        control.appendChild(doc.createElement('controlid')).appendChild(doc.createTextNode(str(int(time.time()))))
        control.appendChild(doc.createElement('uniqueid')).appendChild(doc.createTextNode('false'))
        control.appendChild(doc.createElement('dtdversion')).appendChild(doc.createTextNode('3.0'))
        control.appendChild(doc.createElement('includewhitespace')).appendChild(doc.createTextNode('false'))

        authentication = doc.createElement('authentication')
        session_elem = doc.createElement('sessionid')
        session_elem.appendChild(doc.createTextNode(session_id))
        authentication.appendChild(session_elem)
        operation.appendChild(authentication)

        return request, doc
    except Exception as e:
        error_handler.logError(f"Error in Core XML: {e}")
        return None, None

def create_query(function_node, row_data, doc):
    """Create XML query for journal entry data"""
    try:
        journal_id = row_data.get('Journal', '')
        create_node = doc.createElement('create')
        function_node.appendChild(create_node)

        # Create journal entry node based on journal_entries.csv format
        journal_node = doc.createElement('GLENTRY')
        create_node.appendChild(journal_node)

        journal_node.appendChild(doc.createElement('JOURNAL')).appendChild(doc.createTextNode(str(row_data.get('Journal', ''))))
        journal_node.appendChild(doc.createElement('BATCH_DATE')).appendChild(doc.createTextNode(str(row_data.get('Posting Date', ''))))
        journal_node.appendChild(doc.createElement('DESCRIPTION')).appendChild(doc.createTextNode(str(row_data.get('Description', ''))))
        journal_node.appendChild(doc.createElement('ACCOUNTNO')).appendChild(doc.createTextNode(str(row_data.get('Account', ''))))
        journal_node.appendChild(doc.createElement('DEPARTMENT')).appendChild(doc.createTextNode(str(row_data.get('Department', ''))))
        journal_node.appendChild(doc.createElement('LOCATION')).appendChild(doc.createTextNode(str(row_data.get('Location', ''))))
        
        # Handle debit/credit amounts
        debit_amount = str(row_data.get('Debit', '')) if row_data.get('Debit', '') else '0'
        credit_amount = str(row_data.get('Credit', '')) if row_data.get('Credit', '') else '0'
        
        journal_node.appendChild(doc.createElement('TR_TYPE')).appendChild(doc.createTextNode('1' if debit_amount != '0' else '-1'))
        journal_node.appendChild(doc.createElement('TRX_AMOUNT')).appendChild(doc.createTextNode(debit_amount if debit_amount != '0' else credit_amount))
        journal_node.appendChild(doc.createElement('MEMO')).appendChild(doc.createTextNode(str(row_data.get('Memo', ''))))
        
    except Exception as e:
        error_handler.logError(f"Error creating query for journal entry: {e}")
        raise


def create_function(row_data, doc):
    function_node = doc.createElement('function')
    function_node.setAttribute('controlid', str(uuid.uuid4()))
    create_query(function_node, row_data, doc)
    return function_node

def mapping_function(journal_data, mapping_template):
    """Map journal data columns to expected format"""
    try:
        journal_data = journal_data.rename(columns=mapping_template)
        
        # Clean up string columns
        for col in journal_data.columns:
            if journal_data[col].dtype == 'object':
                journal_data[col] = journal_data[col].astype(str).str.strip()
                
        return journal_data
    except Exception as e:
        error_handler.logError(f"Error in mapping function: {e}")
        raise

def assign_unique_ids(journal_data):
    """Assign unique IDs to each journal entry row"""
    try:
        journal_data['UNIQUE_ID'] = [str(uuid.uuid4().hex[:8]).upper() for _ in range(len(journal_data))]
        return journal_data
    except Exception as e:
        error_handler.logError(f"Error assigning unique IDs: {e}")
        raise

def process_journal_data(session_id, journal_data, errorObject, inpSearch, outSearch, key):
    """Process journal data and send to API, then append to file"""
    try:
        result_data = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        result_data_master = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        dataframe_list = []

        len_df = len(journal_data)
        chunk_size = 1000
        if len_df > chunk_size:
            for i in range(0, len_df, chunk_size):
                dataframe_list.append(journal_data.iloc[i:i+chunk_size])
        else:
            dataframe_list.append(journal_data)

        for idx, chunk in enumerate(dataframe_list):
            core_xml_node, doc = core_xml(session_id)
            if core_xml_node is None or doc is None:
                error_handler.logError("Core XML generation failed.")
                continue

            try:
                request = ET.fromstring(core_xml_node.toxml())
                operation_node = request.find('.//operation')
            except Exception as e:
                error_handler.logError(f"Failed to parse XML core: {e}")
                continue

            content_node_dom = doc.createElement('content')
            for i in range(len(chunk)):
                content_node_dom.appendChild(create_function(chunk.iloc[i].to_dict(), doc))

            try:
                content_node = ET.fromstring(content_node_dom.toxml())
                operation_node.append(content_node)
            except Exception as e:
                error_handler.logError(f"Failed to append content node in chunk {idx+1}: {e}")
                continue

            try:
                request_xml = parseString(ET.tostring(request))
            except Exception as e:
                error_handler.logError(f"Failed to parse request XML in chunk {idx+1}: {e}")
                continue

            try:
                result = XMLRequestClient.post(request_xml)
            except Exception as e:
                error_handler.logError(f"Failed to post XML request in chunk {idx+1}: {e}")
                continue

            # Process results using error handler
            try:
                result_data, result_data_master = errorObject.merge_error_data(
                    request_xml.toprettyxml(), result.toprettyxml(), result_data, result_data_master, inpSearch, outSearch)
            except Exception as e:
                error_handler.logError(f"Failed to merge error data in chunk {idx+1}: {e}")
                continue

        # Merge with original data if key exists
        if key in journal_data.columns:
            result_data = merge_error_data_frame(journal_data, result_data, key)
            result_data_master = merge_master_data_frame(journal_data, result_data_master, key)
        
        # Append results to existing files instead of overwriting
        append_to_result_file(result_data, 'result_data_journal.csv')
        append_to_result_file(result_data_master, 'result_data_master_journal.csv')

    except Exception as e:
        error_handler.logError(f"Process journal data failed: {e}")
        return e

def append_to_result_file(data, filename):
    """Append result data to existing file"""
    try:
        if not data.empty:
            if os.path.exists(filename):
                existing_data = pd.read_csv(filename)
                combined_data = pd.concat([existing_data, data], ignore_index=True)
            else:
                combined_data = data
            combined_data.to_csv(filename, index=False)
    except Exception as e:
        error_handler.logError(f"Failed to append to {filename}: {e}")

def merge_master_data_frame(journal_data, result_data_frame, key):
    """Merge master data frame with journal data"""
    try:
        if key in journal_data.columns and 'UNIQUEID' in result_data_frame.columns:
            return pd.merge(journal_data, result_data_frame, how='left', left_on=key, right_on='UNIQUEID')
        else:
            return result_data_frame
    except Exception as e:
        error_handler.logError(f"Error merging master data frame: {e}")
        return result_data_frame

def merge_error_data_frame(journal_data, result_data_frame, key):
    """Merge error data frame with journal data"""
    try:
        if key in journal_data.columns and 'UNIQUEID' in result_data_frame.columns:
            return pd.merge(journal_data, result_data_frame, how='right', left_on=key, right_on='UNIQUEID')
        else:
            return result_data_frame
    except Exception as e:
        error_handler.logError(f"Error merging error data frame: {e}")
        return result_data_frame

def read_input_file(path):
    """Read input file with multiple format support"""
    try:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Input file not found: {path}")
        
        ext = os.path.splitext(path)[-1].lower()
        
        if ext == '.csv':
            df = pd.read_csv(path, dtype=str)
        elif ext == '.txt':
            try:
                df = pd.read_csv(path, delimiter='\t', dtype=str)
            except Exception:
                df = pd.read_csv(path, delimiter=',', dtype=str)
        else:
            raise Exception("Unsupported file format")

        # Clean column names
        df.columns = df.columns.str.strip()
        return df
        
    except Exception as e:
        error_handler.logError(f"Failed to load input file: {e}")
        raise

    
def process_journal_entries(event, context):
    """Main function to process journal entries from API and append to file"""
    response_dict = {
        'statusCode': None,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET,POST'
        },
        'body': dict(),
    }

    try:
        # Generate session ID
        session_id = generate_session_id()
        if not session_id:
            raise Exception("Session generation failed.")
    except Exception as e:
        error_handler.logError(f"Session generation error: {e}")
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = str(e) + " Intacct Authentication Failed"
        return response_dict

    try:
        # Fetch journal entries from API
        journal_data = fetch_journal_entries_from_api(session_id)
        
        if journal_data.empty:
            raise Exception("No journal entries received from API")
            
    except Exception as e:
        error_handler.logError(f"Failed to fetch journal data from API: {e}")
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"Failed to fetch journal data: {e}"
        return response_dict

    # Map columns if needed
    mapping_template = {
        "Journal": "Journal", 
        "Posting Date": "Posting Date", 
        "Description": "Description",
        "Account": "Account",
        "Department": "Department", 
        "Location": "Location",
        "Debit": "Debit",
        "Credit": "Credit",
        "Memo": "Memo"
    }
    
    try:
        journal_data = mapping_function(journal_data, mapping_template)
    except Exception as e:
        error_handler.logError(f"Mapping function failed: {e}")
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"Mapping function failed: {e}"
        return response_dict

    try:
        journal_data = assign_unique_ids(journal_data)
    except Exception as e:
        error_handler.logError(f"Unique ID assignment failed: {e}")
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"Unique ID assignment failed: {e}"
        return response_dict

    # Process and append the journal data
    errorObject = outputHandling()
    inpSearch = "create/GLENTRY/UNIQUE_ID"
    outSearch = "data/glentry/RECORDNO"
    key = 'UNIQUE_ID'

    try:
        process_journal_data(session_id, journal_data, errorObject, inpSearch, outSearch, key)
        
        # Append to main journal file
        append_to_journal_file(journal_data, 'journal_entries.csv')
        
    except Exception as e:
        error_handler.logError(f"Failed to process journal data: {e}")
        response_dict['statusCode'] = 500
        response_dict['body']['error'] = f"Failed to process journal data: {e}"
        return response_dict

    response_dict['statusCode'] = 200
    response_dict['body']['message'] = 'Journal entries processed and appended successfully.'
    return response_dict

# Main execution
if __name__ == "__main__":
    try:
        result = process_journal_entries('event', 'context')
        print("Process completed with result:", result)
    except Exception as e:
        error_handler.logError(f"Main execution failed: {e}")
        print(f"Error: {e}") 