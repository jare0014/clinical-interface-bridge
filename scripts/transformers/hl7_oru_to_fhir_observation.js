/**
 * Mirth Connect JavaScript Transformer: HL7 v2.x ORU_R01 -> FHIR R4 Observation Resource
 *
 * Ingests inbound HL7 v2.5.1 ORU_R01 clinical laboratory results.
 * Maps OBX observation segments into HL7 FHIR R4 Observation resources.
 * Evaluates abnormal flags (OBX-8) for critical panic values ('HH', 'LL', 'PANIC')
 * and triggers notification flags in the channel map.
 */

function transformORUtoFHIRObservations(msg) {
    var parsedMsg = msg;
    if (!parsedMsg || typeof parsedMsg['PID'] === 'undefined' || parsedMsg['PID'].length() === 0) {
        try {
            var raw = connectorMessage.getRawData();
            var props = new Packages.com.mirth.connect.plugins.datatypes.hl7v2.HL7v2DataTypeProperties();
            var serializer = new Packages.com.mirth.connect.plugins.datatypes.hl7v2.ER7Serializer(props.getSerializerProperties());
            var xmlStr = serializer.toXML(raw);
            parsedMsg = new XML(xmlStr);
        } catch (e) {
            logger.error("Fallback parsing failed in ORU transformer: " + e.message);
        }
    }

    var pid = parsedMsg['PID'];
    var obr = parsedMsg['OBR'];
    var obxList = parsedMsg['OBX'];

    // Patient Context
    var mrn = pid['PID.3']['PID.3.1'].toString();

    // Order Context
    var placerOrderNumber = obr['OBR.2']['OBR.2.1'].toString();
    var observationDateTime = obr['OBR.7']['OBR.7.1'].toString(); // YYYYMMDDHHMMSS

    // Format ISO-8601 Timestamp
    var isoEffectiveDate = new Date().toISOString();
    if (observationDateTime && observationDateTime.length >= 14) {
        var y = observationDateTime.substring(0, 4);
        var m = observationDateTime.substring(4, 6);
        var d = observationDateTime.substring(6, 8);
        var hr = observationDateTime.substring(8, 10);
        var min = observationDateTime.substring(10, 12);
        var sec = observationDateTime.substring(12, 14);
        isoEffectiveDate = y + '-' + m + '-' + d + 'T' + hr + ':' + min + ':' + sec + 'Z';
    }

    var observations = [];
    var hasCriticalPanicValue = false;
    var panicAlerts = [];

    // Ensure obxList is iterable (handles E4X XMLList, standard Arrays, or single objects)
    var numObx = 1;
    try {
        numObx = obxList.length();
    } catch (e) {
        numObx = (typeof obxList.length === 'number') ? obxList.length : 1;
    }

    for (var i = 0; i < numObx; i++) {
        var obx = (obxList && typeof obxList[i] !== 'undefined') ? obxList[i] : obxList;

        var setID = (obx['OBX.1']['OBX.1.1'].toString() || obx['OBX.1'].toString() || '').trim();
        var valueType = (obx['OBX.2']['OBX.2.1'].toString() || obx['OBX.2'].toString() || 'NM').trim();
        var loincCode = (obx['OBX.3']['OBX.3.1'].toString() || obx['OBX.3'].toString() || '').trim();
        var testName = (obx['OBX.3']['OBX.3.2'].toString() || '').trim();
        var codeSystem = (obx['OBX.3']['OBX.3.3'].toString() || 'LN').trim();

        var rawValue = (obx['OBX.5']['OBX.5.1'].toString() || obx['OBX.5'].toString() || '').trim();
        var units = (obx['OBX.6']['OBX.6.1'].toString() || obx['OBX.6'].toString() || '').trim();
        var refRange = (obx['OBX.7']['OBX.7.1'].toString() || obx['OBX.7'].toString() || '').trim();
        var abnormalFlag = (obx['OBX.8']['OBX.8.1'].toString() || obx['OBX.8'].toString() || '').trim().toUpperCase();
        var resultStatus = (obx['OBX.11']['OBX.11.1'].toString() || obx['OBX.11'].toString() || 'F').trim();

        // Check for Panic / Critical Thresholds
        var isPanic = (abnormalFlag === 'HH' || abnormalFlag === 'LL' || abnormalFlag === 'PANIC' || abnormalFlag === 'CRIT');
        if (isPanic) {
            hasCriticalPanicValue = true;
            panicAlerts.push({
                mrn: mrn,
                testName: testName,
                loincCode: loincCode,
                value: rawValue,
                units: units,
                flag: abnormalFlag,
                refRange: refRange
            });
        }

        // Build FHIR Observation Resource
        var fhirObservation = {
            resourceType: "Observation",
            status: resultStatus === 'F' ? 'final' : 'preliminary',
            category: [
                {
                    coding: [
                        {
                            system: "http://terminology.hl7.org/CodeSystem/observation-category",
                            code: "laboratory",
                            display: "Laboratory"
                        }
                    ]
                }
            ],
            code: {
                coding: [
                    {
                        system: codeSystem === 'LN' ? "http://loinc.org" : "urn:oid:local.lab.codes",
                        code: loincCode,
                        display: testName
                    }
                ],
                text: testName
            },
            subject: {
                reference: "Patient?identifier=urn:oid:enterprise.hospital.mrn|" + mrn
            },
            effectiveDateTime: isoEffectiveDate,
            issued: new Date().toISOString()
        };

        // Value parsing
        if (valueType === 'NM' && !isNaN(parseFloat(rawValue))) {
            fhirObservation.valueQuantity = {
                value: parseFloat(rawValue),
                unit: units,
                system: "http://unitsofmeasure.org",
                code: units
            };
        } else {
            fhirObservation.valueString = rawValue;
        }

        // Interpretation (Abnormal / Panic Flags)
        if (abnormalFlag) {
            var interpCode = abnormalFlag;
            var interpDisplay = "Abnormal";
            if (abnormalFlag === 'HH') { interpCode = 'HU'; interpDisplay = 'Significantly high'; }
            else if (abnormalFlag === 'LL') { interpCode = 'LU'; interpDisplay = 'Significantly low'; }
            else if (abnormalFlag === 'H') { interpCode = 'H'; interpDisplay = 'High'; }
            else if (abnormalFlag === 'L') { interpCode = 'L'; interpDisplay = 'Low'; }

            fhirObservation.interpretation = [
                {
                    coding: [
                        {
                            system: "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                            code: interpCode,
                            display: interpDisplay
                        }
                    ]
                }
            ];
        }

        // Reference Range
        if (refRange) {
            fhirObservation.referenceRange = [
                {
                    text: refRange
                }
            ];
        }

        observations.push(fhirObservation);
    }

    // Set Channel Map Variables for Routing & Downstream Destinations
    channelMap.put('patientMRN', mrn);
    channelMap.put('hasCriticalPanicValue', hasCriticalPanicValue);
    channelMap.put('panicAlertDetails', JSON.stringify(panicAlerts));
    channelMap.put('fhirObservationsJson', JSON.stringify(observations));
    if (observations.length > 0) {
        channelMap.put('fhirObservationJson', JSON.stringify(observations[0]));
    }

    return observations.length > 0 ? JSON.stringify(observations[0]) : "{}";
}

// Mirth Execution Context Hook
try {
    msg = transformORUtoFHIRObservations(msg);
} catch (err) {
    logger.error("Error transforming ORU_R01 to FHIR Observation: " + err.message);
    throw err;
}
