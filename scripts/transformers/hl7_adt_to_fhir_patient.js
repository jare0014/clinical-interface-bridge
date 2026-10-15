/**
 * Mirth Connect JavaScript Transformer: HL7 v2.x ADT -> FHIR R4 Patient Resource
 *
 * Ingests inbound HL7 v2.5.1 ADT_A01 / ADT_A08 messages.
 * Maps patient demographics into a valid HL7 FHIR R4 Patient resource.
 *
 * Compatible with NextGen Connect / Mirth Connect 3.x / 4.x JavaScript Engine.
 */

function transformADTtoFHIR(msg) {
    var parsedMsg = msg;
    if (!parsedMsg || typeof parsedMsg['PID'] === 'undefined' || parsedMsg['PID'].length() === 0) {
        try {
            var raw = connectorMessage.getRawData();
            var props = new Packages.com.mirth.connect.plugins.datatypes.hl7v2.HL7v2DataTypeProperties();
            var serializer = new Packages.com.mirth.connect.plugins.datatypes.hl7v2.ER7Serializer(props.getSerializerProperties());
            var xmlStr = serializer.toXML(raw);
            parsedMsg = new XML(xmlStr);
        } catch (e) {
            logger.error("Fallback parsing failed in ADT transformer: " + e.message);
        }
    }

    // Extract HL7 segments
    var msh = parsedMsg['MSH'];
    var pid = parsedMsg['PID'];
    var pv1 = parsedMsg['PV1'];

    // Extract MRN / Identifiers from PID-3
    var mrn = pid['PID.3']['PID.3.1'].toString();
    var assigningAuthority = (pid['PID.3']['PID.3.4']['PID.3.4.1'].toString() || pid['PID.3']['PID.3.4'].toString() || 'HOSPITAL_EMR').trim();

    // Extract Patient Name from PID-5
    var familyName = (pid['PID.5']['PID.5.1']['PID.5.1.1'].toString() || pid['PID.5']['PID.5.1'].toString() || '').trim();
    var givenName = pid['PID.5']['PID.5.2'].toString();
    var middleName = pid['PID.5']['PID.5.3'].toString() || '';

    // Extract DOB (PID-7) formatted as YYYYMMDD -> YYYY-MM-DD
    var rawDob = pid['PID.7']['PID.7.1'].toString();
    var formattedDob = null;
    if (rawDob && rawDob.length >= 8) {
        formattedDob = rawDob.substring(0, 4) + '-' + rawDob.substring(4, 6) + '-' + rawDob.substring(6, 8);
    }

    // Extract Gender (PID-8) mapping to FHIR valueset: male | female | other | unknown
    var rawGender = pid['PID.8']['PID.8.1'].toString().toUpperCase();
    var fhirGender = 'unknown';
    if (rawGender === 'M') fhirGender = 'male';
    else if (rawGender === 'F') fhirGender = 'female';
    else if (rawGender === 'O') fhirGender = 'other';

    // Extract Address (PID-11)
    var line1 = (pid['PID.11']['PID.11.1']['PID.11.1.1'].toString() || pid['PID.11']['PID.11.1'].toString() || '').trim();
    var city = pid['PID.11']['PID.11.3'].toString();
    var state = pid['PID.11']['PID.11.4'].toString();
    var postalCode = pid['PID.11']['PID.11.5'].toString();

    // Extract Telecom / Phone (PID-13)
    var phone = pid['PID.13']['PID.13.1'].toString() || pid['PID.13']['PID.13.12'].toString() || '';

    // Construct FHIR R4 Patient JSON payload
    var fhirPatient = {
        resourceType: "Patient",
        identifier: [
            {
                use: "usual",
                type: {
                    coding: [
                        {
                            system: "http://terminology.hl7.org/CodeSystem/v2-0203",
                            code: "MR",
                            display: "Medical Record Number"
                        }
                    ]
                },
                system: "urn:oid:enterprise.hospital.mrn",
                value: mrn
            }
        ],
        active: true,
        name: [
            {
                use: "official",
                family: familyName,
                given: middleName ? [givenName, middleName] : [givenName]
            }
        ],
        gender: fhirGender,
        birthDate: formattedDob,
        address: [
            {
                use: "home",
                line: line1 ? [line1] : [],
                city: city || "",
                state: state || "",
                postalCode: postalCode || "",
                country: "USA"
            }
        ],
        telecom: phone ? [
            {
                system: "phone",
                value: phone,
                use: "home"
            }
        ] : []
    };

    // Export payload and routing metadata to Mirth channel map
    channelMap.put('patientMRN', mrn);
    channelMap.put('patientFullName', familyName + ', ' + givenName);
    channelMap.put('fhirPatientJson', JSON.stringify(fhirPatient));

    return JSON.stringify(fhirPatient);
}

// Mirth Execution Context Hook
try {
    msg = transformADTtoFHIR(msg);
} catch (err) {
    logger.error("Error transforming ADT to FHIR Patient: " + err.message);
    throw err;
}
