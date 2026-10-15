import com.mirth.connect.client.core.Client;
import com.mirth.connect.model.Channel;
import com.mirth.connect.model.Connector;
import com.mirth.connect.model.Filter;
import com.mirth.connect.model.Transformer;
import com.mirth.connect.model.DashboardStatus;
import com.mirth.connect.model.converters.ObjectXMLSerializer;
import com.mirth.connect.connectors.tcp.TcpReceiverProperties;
import com.mirth.connect.connectors.http.HttpDispatcherProperties;
import com.mirth.connect.donkey.model.channel.ListenerConnectorProperties;
import com.mirth.connect.plugins.datatypes.hl7v2.HL7v2DataTypeProperties;
import com.mirth.connect.plugins.datatypes.json.JSONDataTypeProperties;
import com.mirth.connect.plugins.javascriptstep.JavaScriptStep;

import java.io.File;
import java.io.FileWriter;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;

public class DeployBridgeChannels {

    public static Channel buildADTChannel(String adtScript) {
        Channel channel = new Channel();
        channel.setId("a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d");
        channel.setName("ADT_Inbound_To_FHIR_Patient");
        channel.setDescription("Listens on MLLP 6661 for HL7 v2.x ADT feeds, maps demographics to FHIR R4 Patient resources, and posts to local HAPI FHIR server.");

        // Source Connector (MLLP 6661)
        Connector source = new Connector();
        source.setMetaDataId(0);
        source.setName("MLLP Listener");
        source.setTransportName("TCP Listener");
        source.setMode(Connector.Mode.SOURCE);
        source.setEnabled(true);

        TcpReceiverProperties tcpProps = new TcpReceiverProperties();
        ListenerConnectorProperties lProps = tcpProps.getListenerConnectorProperties();
        lProps.setHost("0.0.0.0");
        lProps.setPort("6661");
        source.setProperties(tcpProps);

        Transformer srcTransformer = new Transformer();
        srcTransformer.setInboundDataType("HL7V2");
        srcTransformer.setOutboundDataType("JSON");
        srcTransformer.setInboundProperties(new HL7v2DataTypeProperties());
        srcTransformer.setOutboundProperties(new JSONDataTypeProperties());

        JavaScriptStep step = new JavaScriptStep();
        step.setName("HL7 ADT to FHIR Patient");
        step.setScript(adtScript);
        step.setSequenceNumber("0");
        step.setEnabled(true);
        srcTransformer.getElements().add(step);

        source.setTransformer(srcTransformer);
        source.setFilter(new Filter());
        
        Transformer srcRespTransformer = new Transformer();
        srcRespTransformer.setInboundDataType("HL7V2");
        srcRespTransformer.setOutboundDataType("HL7V2");
        srcRespTransformer.setInboundProperties(new HL7v2DataTypeProperties());
        srcRespTransformer.setOutboundProperties(new HL7v2DataTypeProperties());
        source.setResponseTransformer(srcRespTransformer);

        channel.setSourceConnector(source);

        // Destination Connector (HAPI FHIR Patient)
        Connector dest = new Connector();
        dest.setMetaDataId(1);
        dest.setName("HAPI FHIR REST POST");
        dest.setTransportName("HTTP Sender");
        dest.setMode(Connector.Mode.DESTINATION);
        dest.setEnabled(true);

        HttpDispatcherProperties httpProps = new HttpDispatcherProperties();
        httpProps.getDestinationConnectorProperties().setRegenerateTemplate(true);
        httpProps.setHost("http://hapi-fhir:8080/fhir/Patient");
        httpProps.setMethod("post");
        httpProps.setContentType("application/fhir+json");
        httpProps.setContent("${fhirPatientJson}");

        Map<String, List<String>> headers = new LinkedHashMap<>();
        headers.put("Content-Type", Collections.singletonList("application/fhir+json"));
        httpProps.setHeadersMap(headers);
        dest.setProperties(httpProps);

        Transformer destTransformer = new Transformer();
        destTransformer.setInboundDataType("JSON");
        destTransformer.setOutboundDataType("JSON");
        destTransformer.setInboundProperties(new JSONDataTypeProperties());
        destTransformer.setOutboundProperties(new JSONDataTypeProperties());
        dest.setTransformer(destTransformer);
        dest.setFilter(new Filter());

        Transformer destRespTransformer = new Transformer();
        destRespTransformer.setInboundDataType("JSON");
        destRespTransformer.setOutboundDataType("JSON");
        destRespTransformer.setInboundProperties(new JSONDataTypeProperties());
        destRespTransformer.setOutboundProperties(new JSONDataTypeProperties());
        dest.setResponseTransformer(destRespTransformer);

        channel.getDestinationConnectors().add(dest);
        return channel;
    }

    public static Channel buildORUChannel(String oruScript) {
        Channel channel = new Channel();
        channel.setId("b2c3d4e5-f6a7-8b9c-0d1e-2f3a4b5c6d7e");
        channel.setName("ORU_R01_Lab_To_FHIR_Observation");
        channel.setDescription("Listens on MLLP 6662 for HL7 v2.x ORU_R01 lab results, maps OBX observations to FHIR R4 Observations, and isolates panic critical values.");

        // Source Connector (MLLP 6662)
        Connector source = new Connector();
        source.setMetaDataId(0);
        source.setName("MLLP Listener");
        source.setTransportName("TCP Listener");
        source.setMode(Connector.Mode.SOURCE);
        source.setEnabled(true);

        TcpReceiverProperties tcpProps = new TcpReceiverProperties();
        ListenerConnectorProperties lProps = tcpProps.getListenerConnectorProperties();
        lProps.setHost("0.0.0.0");
        lProps.setPort("6662");
        source.setProperties(tcpProps);

        Transformer srcTransformer = new Transformer();
        srcTransformer.setInboundDataType("HL7V2");
        srcTransformer.setOutboundDataType("JSON");
        srcTransformer.setInboundProperties(new HL7v2DataTypeProperties());
        srcTransformer.setOutboundProperties(new JSONDataTypeProperties());

        JavaScriptStep step = new JavaScriptStep();
        step.setName("HL7 ORU to FHIR Observation");
        step.setScript(oruScript);
        step.setSequenceNumber("0");
        step.setEnabled(true);
        srcTransformer.getElements().add(step);

        source.setTransformer(srcTransformer);
        source.setFilter(new Filter());

        Transformer srcRespTransformer = new Transformer();
        srcRespTransformer.setInboundDataType("HL7V2");
        srcRespTransformer.setOutboundDataType("HL7V2");
        srcRespTransformer.setInboundProperties(new HL7v2DataTypeProperties());
        srcRespTransformer.setOutboundProperties(new HL7v2DataTypeProperties());
        source.setResponseTransformer(srcRespTransformer);

        channel.setSourceConnector(source);

        // Destination Connector (HAPI FHIR Observation)
        Connector dest = new Connector();
        dest.setMetaDataId(1);
        dest.setName("HAPI FHIR REST POST");
        dest.setTransportName("HTTP Sender");
        dest.setMode(Connector.Mode.DESTINATION);
        dest.setEnabled(true);

        HttpDispatcherProperties httpProps = new HttpDispatcherProperties();
        httpProps.getDestinationConnectorProperties().setRegenerateTemplate(true);
        httpProps.setHost("http://hapi-fhir:8080/fhir/Observation");
        httpProps.setMethod("post");
        httpProps.setContentType("application/fhir+json");
        httpProps.setContent("${fhirObservationJson}");

        Map<String, List<String>> headers = new LinkedHashMap<>();
        headers.put("Content-Type", Collections.singletonList("application/fhir+json"));
        httpProps.setHeadersMap(headers);
        dest.setProperties(httpProps);

        Transformer destTransformer = new Transformer();
        destTransformer.setInboundDataType("JSON");
        destTransformer.setOutboundDataType("JSON");
        destTransformer.setInboundProperties(new JSONDataTypeProperties());
        destTransformer.setOutboundProperties(new JSONDataTypeProperties());
        dest.setTransformer(destTransformer);
        dest.setFilter(new Filter());

        Transformer destRespTransformer = new Transformer();
        destRespTransformer.setInboundDataType("JSON");
        destRespTransformer.setOutboundDataType("JSON");
        destRespTransformer.setInboundProperties(new JSONDataTypeProperties());
        destRespTransformer.setOutboundProperties(new JSONDataTypeProperties());
        dest.setResponseTransformer(destRespTransformer);

        channel.getDestinationConnectors().add(dest);
        return channel;
    }

    public static void main(String[] args) {
        try {
            System.out.println("Initializing Mirth Connect ObjectXMLSerializer (v4.5.2)...");
            ObjectXMLSerializer.getInstance().init("4.5.2");

            String adtScript = new String(Files.readAllBytes(Paths.get("scripts/transformers/hl7_adt_to_fhir_patient.js")));
            String oruScript = new String(Files.readAllBytes(Paths.get("scripts/transformers/hl7_oru_to_fhir_observation.js")));

            Channel adtChannel = buildADTChannel(adtScript);
            Channel oruChannel = buildORUChannel(oruScript);

            System.out.println("Connecting to Mirth Connect REST API at https://localhost:8443...");
            Client client = new Client("https://localhost:8443");
            client.login("admin", "admin");
            System.out.println("Authentication successful!");

            // Upsert ADT Channel
            try {
                client.undeployChannel(adtChannel.getId());
                Thread.sleep(1000);
            } catch (Exception ignored) {}
            try { client.removeChannel(adtChannel.getId()); } catch (Exception ignored) {}
            boolean adtCreated = false;
            try {
                adtCreated = client.createChannel(adtChannel);
            } catch (Exception e) {
                adtCreated = client.updateChannel(adtChannel, true, null);
            }
            System.out.println("ADT Channel created/updated: " + adtCreated);

            // Upsert ORU Channel
            try {
                client.undeployChannel(oruChannel.getId());
                Thread.sleep(1000);
            } catch (Exception ignored) {}
            try { client.removeChannel(oruChannel.getId()); } catch (Exception ignored) {}
            boolean oruCreated = false;
            try {
                oruCreated = client.createChannel(oruChannel);
            } catch (Exception e) {
                oruCreated = client.updateChannel(oruChannel, true, null);
            }
            System.out.println("ORU Channel created/updated: " + oruCreated);

            // Deploy All Channels
            System.out.println("Triggering redeployAllChannels()...");
            client.redeployAllChannels();

            // Wait for Donkey Engine to initialize sockets
            System.out.println("Awaiting MLLP listener binding on ports 6661 and 6662...");
            Thread.sleep(3000);

            List<DashboardStatus> statuses = client.getChannelStatusList(null, null, false);
            System.out.println("\nActive Deployed Channels (" + (statuses != null ? statuses.size() : 0) + "):");
            if (statuses != null) {
                for (DashboardStatus st : statuses) {
                    System.out.println(" -> " + st.getName() + " [State: " + st.getState() + ", ID: " + st.getChannelId() + "]");
                }
            }

            // Export verified, schema-accurate XML back to channels/
            System.out.println("\nExporting verified channel XML files to channels/ directory...");
            Channel exportedADT = client.getChannel(adtChannel.getId(), false);
            Channel exportedORU = client.getChannel(oruChannel.getId(), false);

            String adtXml = ObjectXMLSerializer.getInstance().serialize(exportedADT);
            String oruXml = ObjectXMLSerializer.getInstance().serialize(exportedORU);

            try (FileWriter fw = new FileWriter("channels/adt_inbound_channel.xml")) { fw.write(adtXml); }
            try (FileWriter fw = new FileWriter("channels/oru_r01_lab_channel.xml")) { fw.write(oruXml); }
            System.out.println("Export complete: channels/adt_inbound_channel.xml & channels/oru_r01_lab_channel.xml updated.");

        } catch (Exception e) {
            e.printStackTrace();
            System.exit(1);
        }
    }
}
