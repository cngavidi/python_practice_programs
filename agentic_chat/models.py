from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from datetime import datetime


@dataclass
class ChatMessage:
    id: Optional[int]
    user: str
    role: str
    content: str
    timestamp: Optional[datetime] = None


@dataclass
class Appointment:
    id: Optional[int]
    patient_name: str
    doctor_name: str
    specialty: Optional[str] = None
    appointment_time: Optional[str] = None
    appointment_date: Optional[str] = None
    requested_time: Optional[str] = None
    requested_date: Optional[str] = None
    duration: str = "30 minutes"
    status: str = "confirmed"


@dataclass
class HospitalData:
    doctors: List[Dict[str, Any]]
    departments: List[Dict[str, Any]]
    policies: Dict[str, Any]
