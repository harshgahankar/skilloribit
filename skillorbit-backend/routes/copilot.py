from fastapi import APIRouter, HTTPException

from data import get_candidates
from models import CopilotQueryRequest, CopilotQueryResponse, CopilotResetResponse, CopilotSuggestionsResponse

router = APIRouter()


@router.post("/query", response_model=CopilotQueryResponse)
def copilot_query(req: CopilotQueryRequest):
    if not req.query.strip():
        raise HTTPException(400, "Query cannot be empty.")
    if not get_candidates():
        return CopilotQueryResponse(answer="Upload a candidate dataset to ask questions about your pool.",
                                    intent="general", sources=[], chunks_used=0, latency_s=0)
    from ml.copilot import RecruiterCopilot, VectorStore, build_candidate_knowledge_base

    store = VectorStore()
    store.build(build_candidate_knowledge_base(n=2000))
    copilot = RecruiterCopilot(vector_store=store)
    copilot.history = [turn.model_dump() for turn in req.history]
    return CopilotQueryResponse(**copilot.query(req.query, top_k=req.top_k))


@router.post("/reset", response_model=CopilotResetResponse)
def copilot_reset():
    return CopilotResetResponse(status="Conversation history cleared")


@router.get("/suggestions", response_model=CopilotSuggestionsResponse)
def copilot_suggestions():
    pool = get_candidates()
    questions = ["Which candidates list Python?", "Show hidden gems in the current pool"] if pool else []
    if len(pool) > 1:
        questions.append(f"Compare {pool[0]['name']} and {pool[1]['name']}.")
    return CopilotSuggestionsResponse(questions=questions)
