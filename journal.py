import pandas as pd
from xml.dom.minidom import parseString, Document
import time
from datetime import date
import uuid
from XMLRequestClient import XMLRequestClient
from errorHandling import outputHandling
from generate_api_session_id import GenerateSession
import configparser
import traceback

# Load config
config = configparser.ConfigParser()
config.read('config.ini')

senderId = config['details']['senderId']
senderPassword = config['details']['senderPassword']
session_id_config = config['details']['session_id']
user_id = config['details']['user_id']
user_password = config['details']['user_password']
company_id = config['details']['company_id']
location_id = config['details']['location_id']
posting_date = str(date.today())
mod_date = posting_date.replace("-", "")

def generate_session1(senderId, senderPassword, user_id, user_password, company_id, location_id, session_id_config):
    try:
        if not session_id_config or session_id_config.strip() == "":
            client = XMLRequestClient()
            session_manager = GenerateSession(xml_client=client)
            return session_manager.get_session(senderId, senderPassword, user_id, user_password, company_id, location_id)
        return session_id_config, 200
    except Exception as e:
        print("Error generating session:", str(e))
        traceback.print_exc()
        return [str(e), 401]

def core_xml(session_id):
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
        print("Error in Core Xml", e)
        traceback.print_exc()
        return 0, None

def safe_text(value):
    if pd.isna(value):
        return ''
    return str(value)

def generate_gl_batches(df, doc, content_node):
   
    header_cols = ['Journal', 'Posting Date', 'Batch Title', 'State']
    headers = df[header_cols].drop_duplicates()

    for _, header in headers.iterrows():
        journal = header['Journal']
        post_date = header['Posting Date']
        title = header['Batch Title']
        state = header.get('State', 'Draft')  

        function = doc.createElement('function')
        function.setAttribute('controlid', str(uuid.uuid4()))

        create = doc.createElement('create')
        glbatch = doc.createElement('GLBATCH')

        # GL Header Fields
        glbatch.appendChild(doc.createElement('JOURNAL')).appendChild(doc.createTextNode(journal))
        glbatch.appendChild(doc.createElement('BATCH_DATE')).appendChild(doc.createTextNode(post_date))
        glbatch.appendChild(doc.createElement('BATCH_TITLE')).appendChild(doc.createTextNode(title))
        glbatch.appendChild(doc.createElement('STATE')).appendChild(doc.createTextNode(state))
        # Filter matching entries for this GL header
        entry_rows = df[
            (df['Journal'] == journal) &
            (df['Posting Date'] == post_date) &
            (df['Batch Title'] == title)
        ]

        # Add GL Entries
        entries = doc.createElement('ENTRIES')
        for _, row in entry_rows.iterrows():
            entry = doc.createElement('GLENTRY')
            entry.appendChild(doc.createElement('ACCOUNTNO')).appendChild(doc.createTextNode(str(row['Account'])))
            entry.appendChild(doc.createElement('DEPARTMENT')).appendChild(doc.createTextNode(str(row['Department'])))
            entry.appendChild(doc.createElement('LOCATION')).appendChild(doc.createTextNode(str(row['Location'])))
            entry.appendChild(doc.createElement('CURRENCY')).appendChild(doc.createTextNode(str(row['Currency'])))

            if row['Debit'] > 0:
                entry.appendChild(doc.createElement('TR_TYPE')).appendChild(doc.createTextNode("1"))
                entry.appendChild(doc.createElement('AMOUNT')).appendChild(doc.createTextNode(str(row['Debit'])))
            else:
                entry.appendChild(doc.createElement('TR_TYPE')).appendChild(doc.createTextNode("-1"))
                entry.appendChild(doc.createElement('AMOUNT')).appendChild(doc.createTextNode(str(row['Credit'])))

            entry.appendChild(doc.createElement('EXCH_RATE_TYPE_ID')).appendChild(doc.createTextNode(str(row['Exchange Rate Type'])))
            entry.appendChild(doc.createElement('DESCRIPTION')).appendChild(doc.createTextNode(str(row['Memo'])))
            entries.appendChild(entry)

        glbatch.appendChild(entries)
        create.appendChild(glbatch)
        function.appendChild(create)
        content_node.appendChild(function)

def process_journal_entries(session_id, journal_data, errorObject):
    try:
        result_data = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        result_data_master = pd.DataFrame(columns=['UNIQUEID', 'Message'])

        core_xml_node, doc = core_xml(session_id)
        if core_xml_node == 0:
            raise Exception("core_xml generation failed.")

        request = doc.documentElement
        operation_node = request.getElementsByTagName('operation')[0]

        content_node = doc.createElement('content')
        generate_gl_batches(journal_data, doc, content_node)
        operation_node.appendChild(content_node)

        request_str = doc.toprettyxml()
        print("Final Request:")
        print(request_str)

        result = XMLRequestClient().post(request_str)
        print("Response:")
        print(result.toprettyxml())

        result_data, result_data_master = errorObject.merge_error_data(
            request_str, result.toprettyxml(), result_data, result_data_master, '', '')

        result_data.to_csv('journal_result_data.csv', index=False)
        result_data_master.to_csv('journal_result_data_master.csv', index=False)

    except Exception as e:
        print("Error processing journal entries:", str(e))
        traceback.print_exc()
        return e

def create_journal(_event, _context):
    response_dict = {
        'statusCode': 'Draft',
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
        session_id = iden[0] if isinstance(iden, (list, tuple)) else iden
        print("Session ID:", session_id)
    except Exception as e:
        print("Error during session generation:", str(e))
        traceback.print_exc()
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = str(e) + " Intacct Authentication Failed"
        return response_dict

    try:
        path = r"C:\\Users\\16144\\Python\\BeginnerTemplateShare\\BeginnerTemplate\\data\\InputData\\journal_entries.csv"
        journal_data = pd.read_csv(path, dtype=str)
        journal_data.columns = journal_data.columns.str.strip().str.title()
        journal_data['Debit'] = pd.to_numeric(journal_data['Debit'], errors='coerce').fillna(0)
        journal_data['Credit'] = pd.to_numeric(journal_data['Credit'], errors='coerce').fillna(0)
        print("Normalized columns:", journal_data.columns.tolist())
    except Exception as e:
        print("Error loading journal data:", str(e))
        traceback.print_exc()
        response_dict['statusCode'] = 500
        response_dict['body']['error'] = str(e) + " Failed to load journal data"
        return response_dict

    try:
        errorObject = outputHandling()
        process_journal_entries(session_id, journal_data, errorObject)
        response_dict['statusCode'] = 200
        response_dict['body']['message'] = 'Journal entries created successfully.'
        return response_dict
    except Exception as e:
        print("Unexpected error:", str(e))
        traceback.print_exc()
        response_dict['statusCode'] = 500
        response_dict['body']['error'] = str(e) + " Journal processing failed"
        return response_dict

if __name__ == "__main__":
    print(create_journal('event', 'context'))
