import pandas as pd
from xml.etree import ElementTree as ET
from xml.dom.minidom import parseString, Document
import time
from datetime import date
import uuid
from XMLRequestClient import XMLRequestClient
from errorHandling import outputHandling
from generate_api_session_id import generateSession
import configparser

# Load config
config = configparser.ConfigParser()
config.read('config.ini')

senderId = config['details']['senderId']
senderPassword = config['details']['senderPassword']
session_id = config['details']['session_id']
user_id = config['details']['user_id']
user_password = config['details']['user_password']
company_id = config['details']['company_id']
location_id = config['details']['location_id']
posting_date = str(date.today())
mod_date = posting_date.replace("-", "")

mapping_template_reverse = {}


def generate_session1(senderId, senderPassword, user_id, user_password, company_id, location_id):
    if config['details']['session_id'] != '':
        return generateSession.Session_gen(senderId, senderPassword, user_id, user_password, company_id, location_id)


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
        print("Error in Core Xml")
        print(type(e), e)
        return 0, None


def create_query(function_node, row_data, doc):
    create_node = doc.createElement('create')
    function_node.appendChild(create_node)

    vendor_node = doc.createElement('VENDOR')
    create_node.appendChild(vendor_node)

    try:
        row_data['VENDORID'] = row_data['VENDORID'].split('.')[0]
    except:
        pass

    vendor_node.appendChild(doc.createElement('VENDORID')).appendChild(doc.createTextNode(str(row_data['VENDORID'])))
    vendor_node.appendChild(doc.createElement('NAME')).appendChild(doc.createTextNode(str(row_data['NAME'])))

    display_contact = doc.createElement('DISPLAYCONTACT')
    display_contact.appendChild(doc.createElement('PRINTAS')).appendChild(doc.createTextNode(str(row_data['PRINTAS'])))
    vendor_node.appendChild(display_contact)


def create_function(row_data, doc):
    function_node = doc.createElement('function')
    function_node.setAttribute('controlid', str(uuid.uuid4()))
    create_query(function_node, row_data, doc)
    return function_node


def mapping_function(vendor_data, mapping_template):
    vendor_data.rename(columns=mapping_template, inplace=True)
    vendor_data['VENDORID'] = vendor_data['VENDORID'].str.strip()
    vendor_data['NAME'] = vendor_data['NAME'].str.strip()
    vendor_data['PRINTAS'] = vendor_data['PRINTAS'].str.strip()
    return vendor_data


def podocument(session_id, vendor_data, errorObject, inpSearch, outSearch, key):
    try:
        result_data = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        result_data_master = pd.DataFrame(columns=['UNIQUEID', 'Message'])
        dataframe_list = []

        len_df = len(vendor_data)
        if len_df > 1000:
            for i in range(0, len_df, 1000):
                dataframe_list.append(vendor_data[i:i+1000])
        else:
            dataframe_list.append(vendor_data)

        for chunk in dataframe_list:
            core_xml_node, doc = core_xml(session_id)
            if core_xml_node == 0:
                raise Exception("core_xml generation failed.")

            request = ET.fromstring(core_xml_node.toxml())
            operation_node = request.find('.//operation')

            content_node_dom = doc.createElement('content')
            for i in range(len(chunk)):
                content_node_dom.appendChild(create_function(chunk.iloc[i], doc))

            content_node = ET.fromstring(content_node_dom.toxml())
            operation_node.append(content_node)

            request = parseString(ET.tostring(request))
            print("Final Request:")
            print(request.toprettyxml())

            result = XMLRequestClient.post(request)
            print("Response:")
            print(result.toprettyxml())

            result_data, result_data_master = errorObject.merge_error_data(
                request.toprettyxml(), result.toprettyxml(), result_data, result_data_master, inpSearch, outSearch)

        result_data = merge_error_data_frame(vendor_data, result_data, key)
        result_data_master = merge_master_data_frame(vendor_data, result_data_master, key)

        result_data.to_csv('result_data.csv', index=False)
        result_data_master.to_csv('result_data_master.csv', index=False)

    except Exception as e:
        print("Uh oh")
        print(e)
        return e


def merge_master_data_frame(vendor_data, result_data_frame, key):
    return pd.merge(vendor_data, result_data_frame, how='left', left_on=key, right_on='UNIQUEID')


def merge_error_data_frame(vendor_data, result_data_frame, key):
    return pd.merge(vendor_data, result_data_frame, how='right', left_on=key, right_on='UNIQUEID')


def create_vendor(_event, _context):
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
        iden = generate_session1(senderId, senderPassword, user_id, user_password, company_id, location_id)
        if not iden:
            raise Exception("Session generation failed.")
        session_id = iden[0] if isinstance(iden, (list, tuple)) else iden
        print("Session ID:", session_id)
    except Exception as e:
        print(e)
        response_dict['statusCode'] = 400
        response_dict['body']['error'] = str(e) + " Intacct Authentication Failed"
        return response_dict

    path = r"C:\Users\16144\Python\BeginnerTemplateShare\BeginnerTemplate\data\InputData\VendorData.csv"
    vendor_data = pd.read_csv(path, dtype=str)

    mapping_template = {"VENDOR_ID": "VENDORID", "NAME": "NAME", "PRINT_AS": "PRINTAS"}
    vendor_data = mapping_function(vendor_data, mapping_template)

    errorObject = outputHandling()
    inpSearch = "create/VENDOR/VENDORID"
    outSearch = "data/vendor/RECORDNO"
    key = 'VENDORID'

    podocument(session_id, vendor_data, errorObject, inpSearch, outSearch, key)
    response_dict['statusCode'] = 200
    response_dict['body']['message'] = 'Vendor creation completed successfully.'

    return response_dict


# Trigger for local testing (optional)
if __name__ == "__main__":
    print(create_vendor('event', 'context'))
