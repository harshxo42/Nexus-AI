from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

router = APIRouter()

class TabItem(BaseModel):
    id: Optional[int] = None
    title: Optional[str] = ""
    url: Optional[str] = ""

class TabClusterRequest(BaseModel):
    tabs: List[TabItem]

@router.post("/cluster")
async def cluster_tabs_by_domain(req: TabClusterRequest):
    clusters: Dict[str, List[Dict[str, Any]]] = {}

    for tab in req.tabs:
        url = tab.url or ""
        if not url or url.startswith("chrome://"):
            continue
        try:
            parsed = urlparse(url)
            domain = parsed.hostname or "other"
            domain = domain.replace("www.", "")
            if domain not in clusters:
                clusters[domain] = []
            clusters[domain].append(tab.model_dump())
        except Exception:
            pass

    return {
        "total_tabs": len(req.tabs),
        "clusters_count": len(clusters),
        "clusters": clusters,
    }
