from typing import Optional, List, Dict, Any, Literal
from pydantic import Field
from ..base import BaseSchema


class InterviewStart(BaseSchema):
    mode: Literal["text", "voice"] = "text"
    realtime: bool = False
    resume_id: int
    target_position: str = "Python后端开发工程师"
    job_description: Optional[str] = Field(default=None, max_length=20000)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    total_questions: int = Field(default=5, ge=3, le=10)


class InterviewStartResponse(BaseSchema):
    interview_id: int
    first_question: str
    question_index: int
    total_questions: int
    gap_analysis_status: str = "not_requested"
    gap_analysis: Optional[Dict[str, Any]] = None


class VoiceTurn(BaseSchema):
    revision: int = Field(ge=0)
    action: Literal["answer", "skip", "supplement", "finish", "finish_supplement"] = "answer"
    answer: str = Field(default="", max_length=5000)


class AnswerSubmit(BaseSchema):
    answer: str = Field(..., min_length=1, max_length=5000)


class AnswerResponse(BaseSchema):
    score: float
    feedback: str
    next_question: Optional[str] = None
    question_index: int
    is_finished: bool


class QuestionScore(BaseSchema):
    question: str
    score: float
    feedback: str


class InterviewReport(BaseSchema):
    interview_id: int
    overall_score: float
    total_questions: int
    report: Dict[str, Any]


class InterviewListItem(BaseSchema):
    interview_id: int
    target_position: str
    difficulty: str
    overall_score: Optional[float] = None
    total_questions: int
    status: str
    created_at: Optional[str] = None
