import pandas as pd
from xml.etree import ElementTree as ET
from xml.dom.minidom import parseString, Document
import time
# from datetime import date
import uuid
from XMLRequestClient import XMLRequestClient
from errorHandling import outputHandling
from generate_api_session_id import generateSession
import configparser
import os

config = configparser.ConfigParser()
config.read('config.ini')
print("[DEBUG] Loaded config.ini")

try:
    senderId = config['details']['senderId']
    senderPassword = config['details']['senderPassword']
    session_id_config = config['details'].get('session_id', '')
    user_id = config['details']['user_id']
    user_password = config['details']['user_password']
    company_id = config['details']['company_id']
    location_id = config['details']['location_id']
    print("[DEBUG] Config values loaded successfully")
except Exception as e:
    print("[ERROR] Failed to load config values:", e)
    raise

def generate_session1(senderId, senderPassword, user_id, user_password, company_id, location_id, session_id_config):
    print("[DEBUG] Generating session...")
    try:
        if not session_id_config:
            session = generateSession.Session_gen(senderId, senderPassword, user_id, user_password, company_id, location_id)
            print("[DEBUG] Session generated:", session)
            return session[0] if isinstance(session, (list, tuple)) else session
        else:
            print("[DEBUG] Using session_id from config.")
            return session_id_config
    except Exception as e:
        print("[ERROR] Session generation failed:", e)
        return None

def core_xml(session_id):
    print("[DEBUG] Building core XML...")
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

        print("[DEBUG] Core XML built successfully")
        return request, doc
    except Exception as e:
        print("[ERROR] Error in Core Xml:", e)
        return 0, None

def create_query(function_node, row_data, doc):
    customer_id = row_data['CUSTOMERID']
    print(f"[DEBUG] Creating query for CUSTOMERID: {customer_id}, Name: {row_data.get('Name', 'N/A')}")
    create_node = doc.createElement('create')
    function_node.appendChild(create_node)

    customer_node = doc.createElement('CUSTOMER')
    create_node.appendChild(customer_node)

    customer_node.appendChild(doc.createElement('CUSTOMERID')).appendChild(doc.createTextNode(customer_id))
    customer_node.appendChild(doc.createElement('NAME')).appendChild(doc.createTextNode(str(row_data.get('Name', ''))))
    customer_node.appendChild(doc.createElement('STATUS')).appendChild(doc.createTextNode(str(row_data.get('STATUS', 'active'))))

    display_contact = doc.createElement('DISPLAYCONTACT')
    display_contact.appendChild(doc.createElement('PRINTAS')).appendChild(doc.createTextNode(str(row_data.get('PRINTAS', ''))))
    customer_node.appendChild(display_contact)


def create_function(row_data, doc):
    function_node = doc.createElement('function')
    function_node.setAttribute('controlid', str(uuid.uuid4()))
    create_query(function_node, row_data, doc)
    return function_node

def mapping_function(customer_data, mapping_template):
    print("[DEBUG] Mapping customer data columns...")
    customer_data = customer_data.rename(columns=mapping_template)
    for col in ['Name', 'PRINTAS']:
        if col in customer_data.columns:
            customer_data[col] = customer_data[col].astype(str).str.strip()
        else:
            raise ValueError(f"Column {col} missing in customer data")
    customer_data['STATUS'] = "active"
    print("[DEBUG] Customer data mapped and cleaned")
    return customer_data

def assign_customer_ids(customer_data):
    print("[DEBUG] Assigning CUSTOMERID to each row...")
    customer_data['CUSTOMERID'] = [str(uuid.uuid4().hex[:8]).upper() for _ in range(len(customer_data))]
    print("[DEBUG] CUSTOMERID assignment complete")
    return customer_data

def podocument(session_id, customer_data, errorObject, inpSearch, outSearch, key):
    print("[DEBUG] Starting podocument process...")
    try:
        result_data = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        result_data_master = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        dataframe_list = []

        len_df = len(customer_data)
        print(f"[DEBUG] Customer data length: {len_df}")
        chunk_size = 1000
        if len_df > chunk_size:
            for i in range(0, len_df, chunk_size):
                dataframe_list.append(customer_data.iloc[i:i+chunk_size])
            print(f"[DEBUG] Data split into {len(dataframe_list)} chunks")
        else:
            dataframe_list.append(customer_data)

        for idx, chunk in enumerate(dataframe_list):
            print(f"[DEBUG] Processing chunk {idx+1}/{len(dataframe_list)}")
            core_xml_node, doc = core_xml(session_id)
            if core_xml_node == 0 or doc is None:
                raise Exception("core_xml generation failed.")

            try:
                request = ET.fromstring(core_xml_node.toxml())
                operation_node = request.find('.//operation')
            except Exception as e:
                print(f"[ERROR] Failed to parse XML core: {e}")
                continue

            content_node_dom = doc.createElement('content')
            for i in range(len(chunk)):
                content_node_dom.appendChild(create_function(chunk.iloc[i].to_dict(), doc))

            try:
                content_node = ET.fromstring(content_node_dom.toxml())
                operation_node.append(content_node)
            except Exception as e:
                print(f"[ERROR] Failed to append content node in chunk {idx+1}: {e}")
                continue

            try:
                request_xml = parseString(ET.tostring(request))
                print("[DEBUG] Final Request XML:")
                # print(request_xml.toprettyxml())
            except Exception as e:
                print(f"[ERROR] Failed to parse request XML in chunk1 {idx+1}: {e}")
                continue

            try:
                result = XMLRequestClient.post(request_xml)
                print("[DEBUG] Response XML:")
                # print(result.toprettyxml())
            except Exception as e:
                print(f"[ERROR] Failed to post XML request in chunk2 {idx+1}: {e}")
                continue

            # try:
            #     result_data, result_data_master = errorObject.merge_error_data(
            #         request_xml.toprettyxml(), result.toprettyxml(), result_data, result_data_master, inpSearch, outSearch)
            # except Exception as e:
            #     print(f"[ERROR] Failed to merge error data in chunk3 {idx+1}: {e}")
            #     continue

        if key in customer_data.columns:
            result_data = merge_error_data_frame(customer_data, result_data, key)
            result_data_master = merge_master_data_frame(customer_data, result_data_master, key)
        else:
            print(f"[WARNING] Key '{key}' not found in customer_data columns. Skipping merge.")
        
        result_data.to_csv('result_data_customer.csv', index=False)
        result_data_master.to_csv('result_data_master_customer.csv', index=False)
        print("[DEBUG] Results saved to CSV files")

    except Exception as e:
        print("[ERROR] podocument failed:", e)
        return e

def merge_master_data_frame(customer_data, result_data_frame, key):
    print("[DEBUG] Merging master data frame...")
    if key in customer_data.columns and 'UNIQUEID' in result_data_frame.columns:
        return pd.merge(customer_data, result_data_frame, how='left', left_on=key, right_on='UNIQUEID')
    else:
        print("[WARNING] Merge keys missing, returning original result_data_frame")
        return result_data_frame

def merge_error_data_frame(customer_data, result_data_frame, key):
    print("[DEBUG] Merging error data frame...")
    if key in customer_data.columns and 'UNIQUEID' in result_data_frame.columns:
        return pd.merge(customer_data, result_data_frame, how='right', left_on=key, right_on='UNIQUEID')
    else:
        print("[WARNING] Merge keys missing, returning original result_data_frame")
        return result_data_frame

def read_input_file(path):
    print(f"[DEBUG] Reading input file: {path}")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Input file not found: {path}")
    
    ext = os.path.splitext(path)[-1].lower()
    
    try:
        if ext == '.csv':
            df = pd.read_csv(path, dtype=str)
        elif ext == '.txt':
            try:
                df = pd.read_csv(path, delimiter='\t', dtype=str)
            except Exception:
                df = pd.read_csv(path, delimiter=',', dtype=str)
        else:
            raise Exception("Unsupported file format")

     
        df.columns = df.columns.str.strip()

        return df
    except Exception as e:
        print("[ERROR] Failed to load input file:", e)
        raise

    
def create_customer(event, context):
    print("[DEBUG] Starting customer creation process...")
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
        iden = generate_session1(senderId, senderPassword, user_id, user_password, company_id, location_id, session_id_config)
        if not iden:
            raise Exception("Session generation failed.")
        session_id = iden
        print("[DEBUG] Session ID:", session_id)
    except Exception as e:
        print("[ERROR] Session generation error:", e)
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = str(e) + " Intacct Authentication Failed"
        return response_dict

    path = r"C:\Users\16144\Python\BeginnerTemplateShare\BeginnerTemplate\data\InputData\CustomerData.csv"
    print(f"[DEBUG] Reading customer data from {path}")
    try:
        customer_data = read_input_file(path)
        print("[DEBUG] Customer data loaded. Columns:", customer_data.columns.tolist())
    except Exception as e:
        print("[ERROR] Failed to read customer data:", e)
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"Failed to read customer data: {e}"
        return response_dict

    mapping_template = {"Name": "Name", "PRINTAS": "PRINTAS"}
    try:
        customer_data = mapping_function(customer_data, mapping_template)
    except Exception as e:
        print("[ERROR] Mapping function failed:", e)
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"Mapping function failed: {e}"
        return response_dict

    try:
        customer_data = assign_customer_ids(customer_data)
    except Exception as e:
        print("[ERROR] CUSTOMERID assignment failed:", e)
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = f"CUSTOMERID assignment failed: {e}"
        return response_dict

    errorObject = outputHandling()
    inpSearch = "create/CUSTOMER/CUSTOMERID"
    outSearch = "data/customer/RECORDNO"
    key = 'CUSTOMERID'

    podocument(session_id, customer_data, errorObject, inpSearch, outSearch, key)
    response_dict['statusCode'] = 200
    response_dict['body']['message'] = 'Customer creation completed successfully.'

    print("[DEBUG] Customer creation process completed.")
    return response_dict

# if __name__ == "__main__":
#     print("[DEBUG] Running create_customer for local test...")
#     result = create_customer('event', 'context')
#     print("[DEBUG] Final result:", result)
print(create_customer('event', 'context')) 