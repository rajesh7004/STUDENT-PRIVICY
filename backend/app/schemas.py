"""Validated API request schemas."""

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    """Credentials submitted to the login endpoint."""

    username: str
    password: str

class PasswordResetRequest(BaseModel):
    new_password: str
    confirm_password: str


class UserCreate(BaseModel):
    """Fields required to create a role account."""

    username: str = Field(min_length=2, max_length=80)
    email: str
    password: str = Field(min_length=8)
    role: str
    department: str | None = None
    student_id: int | None = None


class UserUpdate(BaseModel):
    """Editable account fields; omitted values remain unchanged."""

    email: str | None = None
    department: str | None = None
    role: str | None = None
    is_active: bool | None = None
    student_id: int | None = None
    password: str | None = Field(default=None, min_length=8)


class StudentCreate(BaseModel):
    """A student profile and its linked student portal account."""

    usn: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    email: str
    phone: str = Field(min_length=7, max_length=40)
    gender: str = Field(min_length=1, max_length=20)
    age: int = Field(ge=16, le=100)
    department: str = Field(min_length=2, max_length=40)
    semester: int = Field(ge=1, le=12)
    pincode: str = Field(min_length=3, max_length=20)
    cgpa: float = Field(ge=0, le=10)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=8)


class StaffStudentUpdate(BaseModel):
    """Department-scoped student profile fields a staff member may maintain."""

    usn: str | None = Field(default=None, min_length=3, max_length=40)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    phone: str | None = Field(default=None, min_length=7, max_length=40)
    gender: str | None = Field(default=None, min_length=1, max_length=20)
    age: int | None = Field(default=None, ge=16, le=100)
    semester: int | None = Field(default=None, ge=1, le=12)
    pincode: str | None = Field(default=None, min_length=3, max_length=20)
    cgpa: float | None = Field(default=None, ge=0, le=10)


class MarkCreate(BaseModel):
    """A new subject mark entered by a department staff member."""

    subject: str = Field(min_length=2, max_length=120)
    semester: int = Field(ge=1, le=12)
    marks: float = Field(ge=0, le=1000)
    max_marks: float = Field(gt=0, le=1000)


class MarkUpdate(BaseModel):
    """An existing subject score update."""

    marks: float | None = Field(default=None, ge=0, le=1000)
    max_marks: float | None = Field(default=None, gt=0, le=1000)


class AttendanceCreate(BaseModel):
    """A subject attendance percentage entered by department staff."""

    subject: str = Field(min_length=2, max_length=120)
    percentage: float = Field(ge=0, le=100)


class AttendanceUpdate(BaseModel):
    """A revised attendance percentage."""

    percentage: float = Field(ge=0, le=100)


class StaffSubjectCreate(BaseModel):
    """A subject record created by department staff."""

    subject: str = Field(min_length=2, max_length=120)
    marks: float = Field(ge=0, le=1000)
    max_marks: float = Field(default=100, gt=0, le=1000)
    attendance: float = Field(ge=0, le=100)


class StaffSubjectUpdate(BaseModel):
    """Optional subject marks, maximum marks, and attendance changes."""

    marks: float | None = Field(default=None, ge=0, le=1000)
    max_marks: float | None = Field(default=None, gt=0, le=1000)
    attendance: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def require_change(self) -> "StaffSubjectUpdate":
        """Reject empty update requests while allowing partial field updates."""
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("Provide marks, maximum marks, or attendance to update")
        return self


class PrivacySettingsUpdate(BaseModel):
    """Administrator controlled anonymization and privacy budget limits."""

    k_value: int = Field(ge=2, le=100)
    default_epsilon: float = Field(gt=0, le=10)
    max_epsilon_staff: float = Field(ge=0.1, le=20)
    daily_budget: float = Field(gt=0, le=50)


class MlTrainRequest(BaseModel):
    """Privacy settings for training the institution-wide dropout-risk model."""

    k: int = Field(default=5, ge=2, le=50)
    epsilon: float = Field(default=2.0, gt=0, le=50)
    seed: int | None = None
