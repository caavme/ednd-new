"""
REST API Interface for the D&D Application
Provides HTTP endpoints for campaign management and player actions
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import logging
from datetime import datetime

from game_state import GameStateManager, Race, CharacterClass, SceneType
from multiplayer import MultiplayerManager
from ai_engine import AIEngine
from rules import RulesEngine, AdvantageType
from auth import AuthManager
from logging_audit import AuditLogger
from config import Config

logger = logging.getLogger(__name__)

# Pydantic models for API requests/responses
class CreateCampaignRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field("", max_length=1000)

class CreateCharacterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    race: Race
    character_class: CharacterClass
    background: str = Field("", max_length=200)
    personality: str = Field("", max_length=500)
    backstory: str = Field("", max_length=1000)

class CreateSceneRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=1000)
    scene_type: SceneType
    player_ids: List[str]

class DiceRollRequest(BaseModel):
    dice: str = Field(..., pattern=r'^\d*d\d+([+-]\d+)?$')  # Fixed: regex -> pattern
    advantage_type: AdvantageType = AdvantageType.NORMAL
    reason: str = Field("", max_length=200)

class AIActionRequest(BaseModel):
    action_description: str = Field(..., min_length=1, max_length=500)
    target_players: Optional[List[str]] = None
    private: bool = False

# Settings models
class AISettingsUpdate(BaseModel):
    backend: Optional[str] = Field(None, pattern=r'^(huggingface|ollama)$')  # Fixed: regex -> pattern
    model_name: Optional[str] = None
    api_url: Optional[str] = None
    temperature: Optional[float] = Field(None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(None, ge=1, le=4096)
    context_length: Optional[int] = Field(None, ge=512, le=8192)
    top_p: Optional[float] = Field(None, ge=0.0, le=1.0)
    top_k: Optional[int] = Field(None, ge=1, le=100)
    repetition_penalty: Optional[float] = Field(None, ge=0.5, le=2.0)
    safety_filters: Optional[bool] = None
    prompt_injection_protection: Optional[bool] = None
    dm_persona: Optional[str] = Field(None, max_length=5000)
    narration_template: Optional[str] = Field(None, max_length=5000)
    npc_dialogue_template: Optional[str] = Field(None, max_length=5000)
    combat_template: Optional[str] = Field(None, max_length=5000)

class GameSettingsUpdate(BaseModel):
    ruleset: Optional[str] = None
    house_rules: Optional[Dict[str, Any]] = None
    initiative_style: Optional[str] = Field(None, pattern=r'^(standard|group|theater)$')  # Fixed: regex -> pattern
    turn_timer_seconds: Optional[int] = Field(None, ge=0, le=3600)
    voting_rules: Optional[str] = Field(None, pattern=r'^(majority|unanimous|gm_override)$')  # Fixed: regex -> pattern
    death_saves_enabled: Optional[bool] = None
    conditions_enabled: Optional[bool] = None
    automatic_hp_tracking: Optional[bool] = None
    critical_hit_confirmation: Optional[bool] = None
    flanking_rules: Optional[bool] = None
    variant_encumbrance: Optional[bool] = None

class MultiplayerSettingsUpdate(BaseModel):
    max_players_per_campaign: Optional[int] = Field(None, ge=1, le=10)
    max_concurrent_scenes: Optional[int] = Field(None, ge=1, le=10)
    message_rate_limit: Optional[int] = Field(None, ge=1, le=100)
    session_timeout_minutes: Optional[int] = Field(None, ge=5, le=480)
    auto_save_interval_seconds: Optional[int] = Field(None, ge=60, le=3600)
    reconnect_grace_period_seconds: Optional[int] = Field(None, ge=0, le=300)
    spectator_mode_enabled: Optional[bool] = None

class ContentSettingsUpdate(BaseModel):
    content_rating: Optional[str] = Field(None, pattern=r'^(PG|PG-13|R)$')  # Fixed: regex -> pattern
    violence_level: Optional[str] = Field(None, pattern=r'^(minimal|moderate|high)$')  # Fixed: regex -> pattern
    profanity_filter: Optional[bool] = None
    harassment_detection: Optional[bool] = None
    custom_filters: Optional[List[str]] = None
    romance_content: Optional[bool] = None
    horror_content: Optional[bool] = None

class UISettingsUpdate(BaseModel):
    theme: Optional[str] = Field(None, pattern=r'^(light|dark|auto)$')  # Fixed: regex -> pattern
    font_size: Optional[str] = Field(None, pattern=r'^(small|medium|large)$')  # Fixed: regex -> pattern
    sound_effects: Optional[bool] = None
    background_music: Optional[bool] = None
    notification_sounds: Optional[bool] = None
    dice_animation: Optional[bool] = None
    chat_timestamps: Optional[bool] = None
    compact_mode: Optional[bool] = None

class SettingsUpdateRequest(BaseModel):
    ai: Optional[AISettingsUpdate] = None
    game: Optional[GameSettingsUpdate] = None
    multiplayer: Optional[MultiplayerSettingsUpdate] = None
    content: Optional[ContentSettingsUpdate] = None
    ui: Optional[UISettingsUpdate] = None

class CampaignResponse(BaseModel):
    id: str
    name: str
    description: str
    dm_id: str
    is_active: bool
    created_at: str
    last_played: str
    player_count: int

class PlayerResponse(BaseModel):
    player_id: str
    username: str
    campaigns: List[str]
    is_active: bool

class GameAPI:
    """Main API router for the D&D application"""
    
    def __init__(
        self,
        game_state_manager: GameStateManager,
        multiplayer_manager: MultiplayerManager,
        ai_engine: AIEngine,
        rules_engine: RulesEngine,
        auth_manager: AuthManager,
        audit_logger: AuditLogger,
        config: Config
    ):
        self.game_state_manager = game_state_manager
        self.multiplayer_manager = multiplayer_manager
        self.ai_engine = ai_engine
        self.rules_engine = rules_engine
        self.auth_manager = auth_manager
        self.audit_logger = audit_logger
        self.config = config
        
        self.router = APIRouter()
        self._setup_routes()
    
    async def get_current_user(self, credentials=None):
        """Get current user (placeholder - would be implemented with proper auth)"""
        # This is a placeholder - in the main.py file, this is properly implemented
        return {"player_id": "demo_player", "username": "demo"}
    
    def _setup_routes(self):
        """Setup API routes"""
        
        # Authentication routes
        @self.router.post("/auth/register")
        async def register_user(username: str, email: str = ""):
            """Register a new user"""
            try:
                player_id = await self.game_state_manager.create_player(username, email)
                token = await self.auth_manager.create_token(player_id, username)
                
                return {
                    "player_id": player_id,
                    "username": username,
                    "token": token
                }
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))
        
        @self.router.post("/auth/login")
        async def login_user(username: str):
            """Login existing user (simplified for demo)"""
            try:
                # Find player by username
                for player in self.game_state_manager.players.values():
                    if player.username == username:
                        token = await self.auth_manager.create_token(player.player_id, username)
                        return {
                            "player_id": player.player_id,
                            "username": username,
                            "token": token
                        }
                
                raise HTTPException(status_code=404, detail="User not found")
            except Exception as e:
                raise HTTPException(status_code=400, detail=str(e))
        
        # Settings management routes
        @self.router.get("/settings")
        async def get_settings(
            current_user=Depends(self.get_current_user),
            category: Optional[str] = Query(None, pattern=r'^(ai|game|multiplayer|content|ui)$')  # Fixed: regex -> pattern
        ):
            """Get current settings"""
            try:
                all_settings = self.config.get_all_settings()
                
                if category:
                    if category in all_settings:
                        return {category: all_settings[category]}
                    else:
                        raise HTTPException(status_code=404, detail=f"Settings category '{category}' not found")
                
                return all_settings
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to get settings: {e}")
                raise HTTPException(status_code=500, detail="Failed to retrieve settings")
        
        @self.router.put("/settings")
        async def update_settings(
            request: SettingsUpdateRequest,
            current_user=Depends(self.get_current_user)
        ):
            """Update application settings"""
            try:
                # Convert request to dictionary, filtering out None values
                settings_dict = {}
                
                if request.ai:
                    ai_dict = {k: v for k, v in request.ai.model_dump().items() if v is not None}  # Fixed: dict() -> model_dump()
                    if ai_dict:
                        settings_dict["ai"] = ai_dict
                
                if request.game:
                    game_dict = {k: v for k, v in request.game.model_dump().items() if v is not None}  # Fixed: dict() -> model_dump()
                    if game_dict:
                        settings_dict["game"] = game_dict
                
                if request.multiplayer:
                    multiplayer_dict = {k: v for k, v in request.multiplayer.model_dump().items() if v is not None}  # Fixed: dict() -> model_dump()
                    if multiplayer_dict:
                        settings_dict["multiplayer"] = multiplayer_dict
                
                if request.content:
                    content_dict = {k: v for k, v in request.content.model_dump().items() if v is not None}  # Fixed: dict() -> model_dump()
                    if content_dict:
                        settings_dict["content"] = content_dict
                
                if request.ui:
                    ui_dict = {k: v for k, v in request.ui.model_dump().items() if v is not None}  # Fixed: dict() -> model_dump()
                    if ui_dict:
                        settings_dict["ui"] = ui_dict
                
                if not settings_dict:
                    raise HTTPException(status_code=400, detail="No settings provided to update")
                
                # Update settings
                success = self.config.update_settings(settings_dict)
                
                if not success:
                    raise HTTPException(status_code=500, detail="Failed to update settings")
                
                # Log the settings change
                await self.audit_logger.log_action(
                    campaign_id="system",
                    player_id=current_user["player_id"],
                    action="update_settings",
                    details={"settings_changed": list(settings_dict.keys())}
                )
                
                # If AI settings were changed, reinitialize AI engine
                if "ai" in settings_dict:
                    try:
                        await self.ai_engine.cleanup()
                        self.ai_engine.config = self.config
                        await self.ai_engine.initialize()
                    except Exception as e:
                        logger.warning(f"Failed to reinitialize AI engine: {e}")
                
                return {
                    "message": "Settings updated successfully",
                    "updated_categories": list(settings_dict.keys()),
                    "timestamp": datetime.utcnow().isoformat()
                }
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to update settings: {e}")
                raise HTTPException(status_code=500, detail="Failed to update settings")
        
        @self.router.post("/settings/reset")
        async def reset_settings(
            current_user=Depends(self.get_current_user),
            category: Optional[str] = Query(None, pattern=r'^(ai|game|multiplayer|content|ui)$')  # Fixed: regex -> pattern
        ):
            """Reset settings to defaults"""
            try:
                success = self.config.reset_to_defaults(category)
                
                if not success:
                    raise HTTPException(status_code=500, detail="Failed to reset settings")
                
                # Log the settings reset
                await self.audit_logger.log_action(
                    campaign_id="system",
                    player_id=current_user["player_id"],
                    action="reset_settings",
                    details={"category": category or "all"}
                )
                
                # If AI settings were reset, reinitialize AI engine
                if category == "ai" or category is None:
                    try:
                        await self.ai_engine.cleanup()
                        self.ai_engine.config = self.config
                        await self.ai_engine.initialize()
                    except Exception as e:
                        logger.warning(f"Failed to reinitialize AI engine: {e}")
                
                return {
                    "message": f"Settings {'for ' + category if category else ''} reset to defaults",
                    "category": category or "all",
                    "timestamp": datetime.utcnow().isoformat()
                }
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to reset settings: {e}")
                raise HTTPException(status_code=500, detail="Failed to reset settings")
        
        @self.router.get("/settings/templates")
        async def get_prompt_templates(current_user=Depends(self.get_current_user)):
            """Get available prompt templates"""
            try:
                return {
                    "current_templates": {
                        "dm_persona": self.config.ai.dm_persona,
                        "narration_template": self.config.ai.narration_template,
                        "npc_dialogue_template": self.config.ai.npc_dialogue_template,
                        "combat_template": self.config.ai.combat_template
                    },
                    "template_variables": {
                        "narration": [
                            "scene_description", "player_list", "recent_actions", 
                            "game_state", "player_input"
                        ],
                        "npc_dialogue": [
                            "npc_name", "npc_description", "location", "context", "player_input"
                        ],
                        "combat": [
                            "round_number", "initiative_order", "current_player", 
                            "combat_state", "player_action"
                        ]
                    },
                    "example_templates": {
                        "simple_narration": """<DM_PERSONA>

Scene: {scene_description}
Players: {player_list}
Action: {player_input}

Describe what happens next.""",
                        
                        "detailed_combat": """<DM_PERSONA>

COMBAT - Round {round_number}
Turn Order: {initiative_order}
Current: {current_player}

Combat Status:
{combat_state}

Player Action: {player_action}

Describe the action and its results. Include dice rolls if needed."""
                    }
                }
                
            except Exception as e:
                logger.error(f"Failed to get prompt templates: {e}")
                raise HTTPException(status_code=500, detail="Failed to retrieve templates")
        
        @self.router.post("/settings/export")
        async def export_settings(current_user=Depends(self.get_current_user)):
            """Export current settings as JSON"""
            try:
                settings = self.config.get_all_settings()
                
                # Add metadata
                export_data = {
                    "exported_at": datetime.utcnow().isoformat(),
                    "exported_by": current_user["username"],
                    "version": "1.0",
                    "settings": settings
                }
                
                await self.audit_logger.log_action(
                    campaign_id="system",
                    player_id=current_user["player_id"],
                    action="export_settings",
                    details={}
                )
                
                return export_data
                
            except Exception as e:
                logger.error(f"Failed to export settings: {e}")
                raise HTTPException(status_code=500, detail="Failed to export settings")
        
        @self.router.post("/settings/import")
        async def import_settings(
            settings_data: Dict[str, Any],
            current_user=Depends(self.get_current_user)
        ):
            """Import settings from JSON data"""
            try:
                if "settings" not in settings_data:
                    raise HTTPException(status_code=400, detail="Invalid settings format")
                
                success = self.config.update_settings(settings_data["settings"])
                
                if not success:
                    raise HTTPException(status_code=500, detail="Failed to import settings")
                
                await self.audit_logger.log_action(
                    campaign_id="system",
                    player_id=current_user["player_id"],
                    action="import_settings",
                    details={"imported_from": settings_data.get("exported_by", "unknown")}
                )
                
                return {
                    "message": "Settings imported successfully",
                    "timestamp": datetime.utcnow().isoformat()
                }
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to import settings: {e}")
                raise HTTPException(status_code=500, detail="Failed to import settings")
        
        # Campaign management routes
        @self.router.post("/campaigns", response_model=dict)
        async def create_campaign(request: CreateCampaignRequest, current_user=Depends(self.get_current_user)):
            """Create a new campaign"""
            try:
                campaign_id = await self.game_state_manager.create_campaign(
                    request.name,
                    request.description,
                    current_user["player_id"]
                )
                
                await self.audit_logger.log_action(
                    campaign_id=campaign_id,
                    player_id=current_user["player_id"],
                    action="create_campaign",
                    details={"name": request.name}
                )
                
                return {"campaign_id": campaign_id, "message": "Campaign created successfully"}
                
            except Exception as e:
                logger.error(f"Failed to create campaign: {e}")
                raise HTTPException(status_code=400, detail=str(e))
        
        @self.router.get("/campaigns", response_model=List[CampaignResponse])
        async def list_campaigns(current_user=Depends(self.get_current_user)):
            """List campaigns accessible to the user"""
            try:
                player = await self.game_state_manager.get_player(current_user["player_id"])
                campaigns = []
                
                # Check if player exists and has campaigns
                if not player:
                    logger.warning(f"Player not found: {current_user['player_id']}")
                    return campaigns  # Return empty list instead of crashing
                
                # Handle case where player.campaigns might be None
                player_campaigns = getattr(player, 'campaigns', [])
                if not player_campaigns:
                    logger.info(f"Player {current_user['player_id']} has no campaigns")
                    return campaigns
                
                for campaign_id in player_campaigns:
                    campaign = await self.game_state_manager.get_campaign(campaign_id)
                    if campaign:
                        # Count active players
                        connected_players = self.multiplayer_manager.connection_manager.get_connected_players(campaign_id)
                        
                        campaigns.append(CampaignResponse(
                            id=campaign.id,
                            name=campaign.name,
                            description=campaign.description,
                            dm_id=campaign.dm_id,
                            is_active=campaign.is_active,
                            created_at=campaign.created_at.isoformat(),
                            last_played=campaign.last_played.isoformat(),
                            player_count=len(connected_players)
                        ))
                
                return campaigns
                
            except Exception as e:
                logger.error(f"Failed to list campaigns: {e}")
                # Return empty list instead of raising error
                return []
        
        @self.router.get("/campaigns/{campaign_id}")
        async def get_campaign(campaign_id: str, current_user=Depends(self.get_current_user)):
            """Get campaign details"""
            try:
                campaign = await self.game_state_manager.get_campaign(campaign_id)
                if not campaign:
                    raise HTTPException(status_code=404, detail="Campaign not found")
                
                # Check if user has access
                player = await self.game_state_manager.get_player(current_user["player_id"])
                if campaign_id not in player.campaigns and campaign.dm_id != current_user["player_id"]:
                    raise HTTPException(status_code=403, detail="Access denied")
                
                # Return filtered view for player
                return await campaign.get_player_view(current_user["player_id"])
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to get campaign {campaign_id}: {e}")
                raise HTTPException(status_code=500, detail="Internal server error")
        
        @self.router.post("/campaigns/{campaign_id}/join")
        async def join_campaign(campaign_id: str, current_user=Depends(self.get_current_user)):
            """Join an existing campaign"""
            try:
                await self.game_state_manager.add_player_to_campaign(
                    current_user["player_id"], campaign_id
                )
                
                await self.audit_logger.log_action(
                    campaign_id=campaign_id,
                    player_id=current_user["player_id"],
                    action="join_campaign"
                )
                
                return {"message": "Joined campaign successfully"}
                
            except Exception as e:
                logger.error(f"Failed to join campaign {campaign_id}: {e}")
                raise HTTPException(status_code=400, detail=str(e))
        
        # Character management routes
        @self.router.post("/campaigns/{campaign_id}/characters")
        async def create_character(
            campaign_id: str,
            request: CreateCharacterRequest,
            current_user=Depends(self.get_current_user)
        ):
            """Create a new character"""
            try:
                character_id = await self.game_state_manager.create_character(
                    campaign_id=campaign_id,
                    player_id=current_user["player_id"],
                    name=request.name,
                    race=request.race,
                    character_class=request.character_class,
                    background=request.background,
                    personality=request.personality
                )
                
                await self.audit_logger.log_action(
                    campaign_id=campaign_id,
                    player_id=current_user["player_id"],
                    action="create_character",
                    details={"character_name": request.name, "race": request.race.value, "class": request.character_class.value}
                )
                
                return {"character_id": character_id, "message": "Character created successfully"}
                
            except Exception as e:
                logger.error(f"Failed to create character: {e}")
                raise HTTPException(status_code=400, detail=str(e))