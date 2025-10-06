import xml.etree.ElementTree as ET
from xml.dom.minidom import Document
import time
import uuid
from XMLRequestClient import XMLRequestClient


class GenerateSession:
    def __init__(self, xml_client=None):
        self.xml_client = xml_client or XMLRequestClient()
        self.final_session_id = None

    def get_session(self, senderId, senderPassword, company_user_id, company_password, company_id, location_id):
        try:
            doc = Document()
            request_el = doc.createElement('request')
            doc.appendChild(request_el)

            # Control block
            control = doc.createElement('control')
            request_el.appendChild(control)
            control.appendChild(doc.createElement('senderid')).appendChild(doc.createTextNode(str(senderId)))
            control.appendChild(doc.createElement('password')).appendChild(doc.createTextNode(str(senderPassword)))
            control.appendChild(doc.createElement('controlid')).appendChild(doc.createTextNode(str(int(time.time()))))
            control.appendChild(doc.createElement('uniqueid')).appendChild(doc.createTextNode('false'))
            control.appendChild(doc.createElement('dtdversion')).appendChild(doc.createTextNode('3.0'))
            control.appendChild(doc.createElement('includewhitespace')).appendChild(doc.createTextNode('false'))

            # Operation block
            operation = doc.createElement('operation')
            request_el.appendChild(operation)

            # Authentication
            authentication = doc.createElement('authentication')
            login = doc.createElement('login')
            login.appendChild(doc.createElement('userid')).appendChild(doc.createTextNode(str(company_user_id)))
            login.appendChild(doc.createElement('companyid')).appendChild(doc.createTextNode(str(company_id)))
            login.appendChild(doc.createElement('password')).appendChild(doc.createTextNode(str(company_password)))
            authentication.appendChild(login)
            operation.appendChild(authentication)

            # Content
            content = doc.createElement('content')
            function = doc.createElement('function')
            function.setAttribute('controlid', str(uuid.uuid4()))

            get_session = doc.createElement('getAPISession')
            get_session.appendChild(doc.createElement('locationid')).appendChild(doc.createTextNode(str(location_id)))
            function.appendChild(get_session)
            content.appendChild(function)
            operation.appendChild(content)

            # Convert XML DOM to string before posting
            xml_string = doc.toprettyxml()

            # Post the XML string and receive raw XML string response
            response = self.xml_client.post(xml_string)

            # If response is a DOM, extract using minidom
            if hasattr(response, 'getElementsByTagName'):
                session_nodes = response.getElementsByTagName('sessionid')
                if session_nodes and session_nodes[0].firstChild and session_nodes[0].firstChild.nodeValue:
                    self.final_session_id = session_nodes[0].firstChild.nodeValue.strip()
                    return [self.final_session_id, 200]
                else:
                    print("Session ID node not found or empty in response:", response.toxml())
                    return ["Session ID not found or empty in response", 401]
            else:
                print("Invalid response object:", response)
                return ["Invalid XML response", 401]

        except Exception as e:
            print("Exception occurred while generating session:", str(e))
            return [str(e), 401]