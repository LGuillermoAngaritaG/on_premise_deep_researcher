from pydantic import BaseModel, Field


class ResponsePlanner(BaseModel):
    response: str  = Field(description="The response to the user's question, it might be a question, or the final plan itself")
    accepted_plan: bool = Field(description="If the user accepted the plan = True, otherwise = False")


class PlanOutput(BaseModel):
    outline: str = Field(description="The outline of the report")
    
class GetHumanInTheLoopInput(BaseModel):
    """Input for getting more information"""
    questions: str

class GetHumanInTheLoopOutput(BaseModel):
    """Response for getting more information"""
    answer: str
    
class GetPlanInput(BaseModel):
    """Input for getting a plan"""
    instructions_for_plan: str

class GetPlanOutput(BaseModel):
    """Response for getting a plan"""
    plan: str
