
"""
Logging and Audit System
Tracks all game actions, maintains session logs, and provides rollback capabilities
"""

import asyncio
import logging
import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import uuid

logger = logging.getLogger(__name__)

@dataclass
class AuditLogEntry:
    """Single audit log entry"""
    id: str
    campaign_id: str
    player_id: str
    action: str
    timestamp: datetime
    details: Dict[str, Any]
    scene_id: Optional[str] = None
    character_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage"""
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AuditLogEntry':
        """Create from dictionary"""
        data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        return cls(**data)

class SessionRecorder:
    """Records detailed session information"""
    
    def __init__(self):
        self.active_sessions: Dict[str, Dict[str, Any]] = {}  # campaign_id -> session_data
        self.session_history: Dict[str, List[Dict[str, Any]]] = {}  # campaign_id -> session list
    
    async def start_session(self, campaign_id: str, dm_id: str, player_ids: List[str]):
        """Start a new session"""
        session_id = str(uuid.uuid4())
        
        session_data = {
            "session_id": session_id,
            "campaign_id": campaign_id,
            "dm_id": dm_id,
            "player_ids": player_ids,
            "start_time": datetime.utcnow(),
            "end_time": None,
            "events": [],
            "chat_log": [],
            "dice_rolls": [],
            "scenes": [],
            "is_active": True
        }
        
        self.active_sessions[campaign_id] = session_data
        logger.info(f"Started session {session_id} for campaign {campaign_id}")
        
        return session_id
    
    async def end_session(self, campaign_id: str):
        """End an active session"""
        if campaign_id in self.active_sessions:
            session_data = self.active_sessions[campaign_id]
            session_data["end_time"] = datetime.utcnow()
            session_data["is_active"] = False
            session_data["duration_minutes"] = (
                session_data["end_time"] - session_data["start_time"]
            ).total_seconds() / 60
            
            # Move to history
            if campaign_id not in self.session_history:
                self.session_history[campaign_id] = []
            
            self.session_history[campaign_id].append(session_data)
            del self.active_sessions[campaign_id]
            
            logger.info(f"Ended session for campaign {campaign_id}")
    
    async def add_event(self, campaign_id: str, event_type: str, data: Dict[str, Any]):
        """Add an event to the active session"""
        if campaign_id in self.active_sessions:
            event = {
                "event_id": str(uuid.uuid4()),
                "type": event_type,
                "timestamp": datetime.utcnow().isoformat(),
                "data": data
            }
            self.active_sessions[campaign_id]["events"].append(event)
    
    async def add_chat_message(
        self, 
        campaign_id: str, 
        player_id: str, 
        character_name: str, 
        message: str,
        message_type: str = "chat"
    ):
        """Add a chat message to the session log"""
        if campaign_id in self.active_sessions:
            chat_entry = {
                "timestamp": datetime.utcnow().isoformat(),
                "player_id": player_id,
                "character_name": character_name,
                "message": message,
                "type": message_type  # "chat", "action", "whisper", "system"
            }
            self.active_sessions[campaign_id]["chat_log"].append(chat_entry)
    
    async def add_dice_roll(
        self,
        campaign_id: str,
        player_id: str,
        dice: str,
        results: List[int],
        total: int,
        reason: str = ""
    ):
        """Add a dice roll to the session log"""
        if campaign_id in self.active_sessions:
            roll_entry = {
                "timestamp": datetime.utcnow().isoformat(),
                "player_id": player_id,
                "dice": dice,
                "results": results,
                "total": total,
                "reason": reason
            }
            self.active_sessions[campaign_id]["dice_rolls"].append(roll_entry)
    
    def get_session_summary(self, campaign_id: str) -> Optional[Dict[str, Any]]:
        """Get summary of current or last session"""
        # Check active session first
        if campaign_id in self.active_sessions:
            session = self.active_sessions[campaign_id]
            return {
                "session_id": session["session_id"],
                "is_active": True,
                "start_time": session["start_time"].isoformat(),
                "duration_minutes": (datetime.utcnow() - session["start_time"]).total_seconds() / 60,
                "player_count": len(session["player_ids"]),
                "event_count": len(session["events"]),
                "chat_messages": len(session["chat_log"]),
                "dice_rolls": len(session["dice_rolls"])
            }
        
        # Check recent sessions
        if campaign_id in self.session_history and self.session_history[campaign_id]:
            last_session = self.session_history[campaign_id][-1]
            return {
                "session_id": last_session["session_id"],
                "is_active": False,
                "start_time": last_session["start_time"].isoformat(),
                "end_time": last_session["end_time"].isoformat(),
                "duration_minutes": last_session["duration_minutes"],
                "player_count": len(last_session["player_ids"]),
                "event_count": len(last_session["events"]),
                "chat_messages": len(last_session["chat_log"]),
                "dice_rolls": len(last_session["dice_rolls"])
            }
        
        return None

class AuditLogger:
    """Main audit logging system"""
    
    def __init__(self, storage_manager):
        self.storage_manager = storage_manager
        self.session_recorder = SessionRecorder()
        self.audit_logs: Dict[str, List[AuditLogEntry]] = {}  # campaign_id -> logs
        self._lock = asyncio.Lock()
    
    async def log_action(
        self,
        campaign_id: str,
        player_id: str,
        action: str,
        details: Dict[str, Any],
        scene_id: Optional[str] = None,
        character_id: Optional[str] = None
    ):
        """Log a player action"""
        async with self._lock:
            entry = AuditLogEntry(
                id=str(uuid.uuid4()),
                campaign_id=campaign_id,
                player_id=player_id,
                action=action,
                timestamp=datetime.utcnow(),
                details=details,
                scene_id=scene_id,
                character_id=character_id
            )
            
            # Add to memory cache
            if campaign_id not in self.audit_logs:
                self.audit_logs[campaign_id] = []
            
            self.audit_logs[campaign_id].append(entry)
            
            # Add to session recorder
            await self.session_recorder.add_event(
                campaign_id,
                action,
                {
                    "player_id": player_id,
                    "details": details,
                    "scene_id": scene_id,
                    "character_id": character_id
                }
            )
            
            # Persist to storage
            await self._save_audit_logs(campaign_id)
            
            logger.debug(f"Logged action: {action} by {player_id} in campaign {campaign_id}")
    
    async def get_recent_actions(
        self,
        campaign_id: str,
        limit: int = 100,
        since: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Get recent actions for a campaign"""
        if campaign_id not in self.audit_logs:
            await self._load_audit_logs(campaign_id)
        
        logs = self.audit_logs.get(campaign_id, [])
        
        # Filter by date if provided
        if since:
            logs = [log for log in logs if log.timestamp >= since]
        
        # Sort by timestamp (newest first) and limit
        logs.sort(key=lambda x: x.timestamp, reverse=True)
        
        return [log.to_dict() for log in logs[:limit]]
    
    async def get_player_actions(
        self,
        campaign_id: str,
        player_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get actions by a specific player"""
        if campaign_id not in self.audit_logs:
            await self._load_audit_logs(campaign_id)
        
        logs = self.audit_logs.get(campaign_id, [])
        player_logs = [log for log in logs if log.player_id == player_id]
        player_logs.sort(key=lambda x: x.timestamp, reverse=True)
        
        return [log.to_dict() for log in player_logs[:limit]]
    
    async def export_session_transcript(
        self,
        campaign_id: str,
        session_id: Optional[str] = None,
        include_secrets: bool = False
    ) -> Dict[str, Any]:
        """Export a complete session transcript"""
        
        # Get session data
        session_data = None
        if session_id:
            # Find specific session
            if campaign_id in self.session_recorder.session_history:
                for session in self.session_recorder.session_history[campaign_id]:
                    if session["session_id"] == session_id:
                        session_data = session
                        break
        else:
            # Get current or last session
            if campaign_id in self.session_recorder.active_sessions:
                session_data = self.session_recorder.active_sessions[campaign_id]
            elif (campaign_id in self.session_recorder.session_history and 
                  self.session_recorder.session_history[campaign_id]):
                session_data = self.session_recorder.session_history[campaign_id][-1]
        
        if not session_data:
            return {"error": "Session not found"}
        
        # Get audit logs for the session timeframe
        start_time = session_data["start_time"]
        end_time = session_data.get("end_time") or datetime.utcnow()
        
        recent_actions = await self.get_recent_actions(campaign_id, limit=1000)
        session_actions = []
        
        for action in recent_actions:
            action_time = datetime.fromisoformat(action["timestamp"])
            if start_time <= action_time <= end_time:
                # Filter secrets if not included
                if not include_secrets and action.get("action") in ["whisper", "secret_check"]:
                    continue
                session_actions.append(action)
        
        return {
            "session_id": session_data["session_id"],
            "campaign_id": campaign_id,
            "start_time": session_data["start_time"].isoformat() if isinstance(session_data["start_time"], datetime) else session_data["start_time"],
            "end_time": session_data.get("end_time").isoformat() if session_data.get("end_time") else None,
            "duration_minutes": session_data.get("duration_minutes"),
            "participants": session_data["player_ids"],
            "chat_log": session_data.get("chat_log", []),
            "dice_rolls": session_data.get("dice_rolls", []),
            "actions": session_actions,
            "events": session_data.get("events", []),
            "exported_at": datetime.utcnow().isoformat(),
            "includes_secrets": include_secrets
        }
    
    async def create_snapshot(self, campaign_id: str, description: str = "") -> str:
        """Create a snapshot of the current game state"""
        snapshot_id = str(uuid.uuid4())
        
        snapshot_data = {
            "snapshot_id": snapshot_id,
            "campaign_id": campaign_id,
            "description": description,
            "created_at": datetime.utcnow().isoformat(),
            "audit_logs": await self.get_recent_actions(campaign_id, limit=1000),
            "session_summary": self.session_recorder.get_session_summary(campaign_id)
        }
        
        # Save snapshot
        await self.storage_manager.save(f"snapshot_{snapshot_id}", snapshot_data)
        
        await self.log_action(
            campaign_id=campaign_id,
            player_id="system",
            action="create_snapshot",
            details={"snapshot_id": snapshot_id, "description": description}
        )
        
        return snapshot_id
    
    async def _save_audit_logs(self, campaign_id: str):
        """Save audit logs to storage"""
        if campaign_id in self.audit_logs:
            log_data = [log.to_dict() for log in self.audit_logs[campaign_id]]
            await self.storage_manager.save(f"audit_logs_{campaign_id}", log_data)
    
    async def _load_audit_logs(self, campaign_id: str):
        """Load audit logs from storage"""
        log_data = await self.storage_manager.load(f"audit_logs_{campaign_id}")
        if log_data:
            self.audit_logs[campaign_id] = [
                AuditLogEntry.from_dict(entry) for entry in log_data
            ]
        else:
            self.audit_logs[campaign_id] = []
    
    async def start_session(self, campaign_id: str, dm_id: str, player_ids: List[str]) -> str:
        """Start a new session"""
        session_id = await self.session_recorder.start_session(campaign_id, dm_id, player_ids)
        
        await self.log_action(
            campaign_id=campaign_id,
            player_id=dm_id,
            action="start_session",
            details={"session_id": session_id, "player_ids": player_ids}
        )
        
        return session_id
    
    async def end_session(self, campaign_id: str):
        """End the current session"""
        await self.session_recorder.end_session(campaign_id)
        
        await self.log_action(
            campaign_id=campaign_id,
            player_id="system",
            action="end_session",
            details={}
        )