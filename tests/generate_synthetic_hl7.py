"""
Synthetic HL7 v2.5.1 Message Generator
Generates realistic, standardized ADT and ORU messages for interface testing.
"""

from datetime import datetime
import os
import random

def format_hl7_timestamp(dt: datetime = None) -> str:
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%Y%m%d%H%M%S")

def generate_control_id() -> str:
    return f"CTL{random.randint(10000000, 99999999)}"

def generate_adt_a01(
    mrn: str = "MRN982341",
    last_name: str = "Sterling",
    first_name: str = "Eleanor",
    dob: str = "19840615",
    gender: str = "F",
    address: str = "742 Evergreen Terrace^^Springfield^IL^62704^USA",
    phone: str = "555-019-2834"
) -> str:
    ts = format_hl7_timestamp()
    ctl_id = generate_control_id()
    
    segments = [
        f"MSH|^~\\&|EPIC_EMR|ST_JUDE_HOSP|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ADT^A01^ADT_A01|{ctl_id}|P|2.5.1",
        f"EVN|A01|{ts}",
        f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||{dob}|{gender}|||{address}||{phone}",
        f"PV1|1|I|MEDSURG^ROOM204^BED1|3|||1234567890^Welch^Marcus^MD^^^NPI||||||||||ADM|{ts}"
    ]
    return "\r".join(segments) + "\r"

def generate_adt_a08(
    mrn: str = "MRN982341",
    last_name: str = "Sterling",
    first_name: str = "Eleanor",
    new_phone: str = "555-998-1122"
) -> str:
    ts = format_hl7_timestamp()
    ctl_id = generate_control_id()
    
    segments = [
        f"MSH|^~\\&|EPIC_EMR|ST_JUDE_HOSP|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ADT^A08^ADT_A08|{ctl_id}|P|2.5.1",
        f"EVN|A08|{ts}",
        f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||19840615|F|||742 Evergreen Terrace^^Springfield^IL^62704^USA||{new_phone}",
        f"PV1|1|I|MEDSURG^ROOM204^BED1|3|||1234567890^Welch^Marcus^MD^^^NPI"
    ]
    return "\r".join(segments) + "\r"

def generate_oru_r01(
    mrn: str = "MRN982341",
    last_name: str = "Sterling",
    first_name: str = "Eleanor",
    is_critical: bool = False
) -> str:
    ts = format_hl7_timestamp()
    ctl_id = generate_control_id()
    order_id = f"ORD{random.randint(100000, 999999)}"

    # If critical, generate life-threatening potassium panic value
    if is_critical:
        k_val = "6.9"
        k_flag = "HH"
    else:
        k_val = "4.2"
        k_flag = "N"

    segments = [
        f"MSH|^~\\&|LAB_INSTRUMENT_DX|CHEM_LAB|MIRTH_ROUTER|CLINICAL_CORE|{ts}||ORU^R01^ORU_R01|{ctl_id}|P|2.5.1",
        f"PID|1||{mrn}^^^HOSPITAL_EMR^MR||{last_name}^{first_name}^^^||19840615|F",
        f"OBR|1|{order_id}|{order_id}|24323-8^Comprehensive Metabolic Panel^LN|||{ts}|||||||||1234567890^Welch^Marcus^MD",
        f"OBX|1|NM|2823-3^Potassium [Moles/volume] in Serum or Plasma^LN|1|{k_val}|mmol/L|3.5-5.1|{k_flag}|||F|||{ts}",
        f"OBX|2|NM|2345-7^Glucose [Mass/volume] in Serum or Plasma^LN|1|98|mg/dL|70-99|N|||F|||{ts}",
        f"OBX|3|NM|2160-0^Creatinine [Mass/volume] in Serum or Plasma^LN|1|0.9|mg/dL|0.5-1.1|N|||F|||{ts}"
    ]
    return "\r".join(segments) + "\r"

if __name__ == "__main__":
    samples_dir = os.path.join(os.path.dirname(__file__), "samples")
    os.makedirs(samples_dir, exist_ok=True)

    adt_msg = generate_adt_a01()
    with open(os.path.join(samples_dir, "sample_adt_a01.hl7"), "w", newline="") as f:
        f.write(adt_msg)

    oru_normal = generate_oru_r01(is_critical=False)
    with open(os.path.join(samples_dir, "sample_oru_r01_normal.hl7"), "w", newline="") as f:
        f.write(oru_normal)

    oru_crit = generate_oru_r01(is_critical=True)
    with open(os.path.join(samples_dir, "sample_oru_r01_critical.hl7"), "w", newline="") as f:
        f.write(oru_crit)

    print(f"Generated 3 sample HL7 v2.5.1 messages in {samples_dir}")
