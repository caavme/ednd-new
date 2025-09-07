"""
Multiplayer Management System
Handles real-time communication, turn management, and concurrent scene handling
"""

import asyncio
import logging
from typing import Dict, List, Set, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict, deque
import json
import uuid

from game_state import GameStateManager, Scene, SceneType, Campaign
from auth import RateLimiter
from rules import RulesEngine

logger = logging.getLogger(__name__)

class ConnectionManager:
    """Manages WebSocket connections for real-time communication"""
    
    def __init__(self):
        self.active_connections: Dict[str, Dict[str, Any]] = {}  # campaign_id -> {player_id: connection_info}
        self.player_to_campaigns: Dict[str, Set[str]] = defaultdict(set)
        
    async def connect(self, websocket, campaign_id: str, player_id: str):
        """Connect a player to a campaign"""
        if campaign_id not in self.active_connections:
            self.active_connections[campaign_id] = {}
        
        self.active_connections[campaign_id][player_id] = {
            "websocket": websocket,
            "connected_at": datetime.utcnow(),
            "last_activity": datetime.utcnow()
        }
        
        self.player_to_campaigns[player_id].add(campaign_id)
        
        logger.info(f"Player {player_id} connected to campaign {campaign_id}")
        
        # Notify other players
        await self.broadcast_to_campaign(campaign_id, {
            "type": "player_connect",
            "player_id": player_id,
            "timestamp": datetime.utcnow().isoformat()
        }, exclude_player=player_id)
    
    async def disconnect(self, campaign_id: str, player_id: str):
        """Disconnect a player from a campaign"""
        if campaign_id in self.active_connections:
            self.active_connections[campaign_id].pop(player_id, None)
            if not self.active_connections[campaign_id]:
                del self.active_connections[campaign_id]
        
        self.player_to_campaigns[player_id].discard(campaign_id)
        
        logger.info(f"Player {player_id} disconnected from campaign {campaign_id}")
    
    async def send_to_player(self, campaign_id: str, player_id: str, message: dict):
        """Send a message to a specific player"""
        if (campaign_id in self.active_connections and 
            player_id in self.active_connections[campaign_id]):
            
            connection_info = self.active_connections[campaign_id][player_id]
            websocket = connection_info["websocket"]
            
            try:
                await websocket.send_text(json.dumps(message))
                connection_info["last_activity"] = datetime.utcnow()
            except Exception as e:
                logger.error(f"Failed to send message to {player_id}: {e}")
                await self.disconnect(campaign_id, player_id)
    
    async def broadcast_to_campaign(self, campaign_id: str, message: dict, exclude_player: Optional[str] = None):
        """Broadcast a message to all players in a campaign"""
        if campaign_id not in self.active_connections:
            return
        
        for player_id in list(self.active_connections[campaign_id].keys()):
            if exclude_player and player_id == exclude_player:
                continue
            await self.send_to_player(campaign_id, player_id, message)
    
    async def send_to_scene(self, campaign_id: str, scene_id: str, message: dict, player_ids: Set[str]):
        """Send a message to players in a specific scene"""
        for player_id in player_ids:
            await self.send_to_player(campaign_id, player_id, {
                **message,
                "scene_id": scene_id
            })
    
    def get_connected_players(self, campaign_id: str) -> Set[str]:
        """Get list of connected players for a campaign"""
        if campaign_id in self.active_connections:
            return set(self.active_connections[campaign_id].keys())
        return set()

class TurnManager:
    """Manages turn order and initiative for scenes"""
    
    def __init__(self, rules_engine):
        self.rules_engine = rules_engine
        self.scene_turns: Dict[str, Dict[str, Any]] = {}  # scene_id -> turn data
        
    def initialize_scene_turns(self, scene: Scene, characters: Dict[str, Any]):
        """Initialize turn order for a scene"""
        turn_data = {
            "turn_order": [],
            "current_turn": 0,
            "round_number": 1,
            "turn_timer": None,
            "waiting_for": set(),  # Players we're waiting for input from
            "initiatives": {}
        }
        
        if scene.scene_type == SceneType.COMBAT:
            # Roll initiative for combat
            initiatives = []
            for char_id in scene.player_ids | scene.npc_ids:
                if char_id in characters:
                    char = characters[char_id]
                    # Roll initiative (d20 + Dex modifier)
                    initiative_roll = self.rules_engine.roll_dice(20, 1) + char.stats.get_modifier("dexterity")
                    initiatives.append((initiative_roll, char_id))
                    turn_data["initiatives"][char_id] = initiative_roll
            
            # Sort by initiative (highest first)
            initiatives.sort(reverse=True, key=lambda x: x[0])
            turn_data["turn_order"] = [char_id for _, char_id in initiatives]
            
        else:
            # For non-combat scenes, use simple order
            turn_data["turn_order"] = list(scene.player_ids) + list(scene.npc_ids)
        
        self.scene_turns[scene.id] = turn_data
        logger.info(f"Initialized turns for scene {scene.id}: {turn_data['turn_order']}")
    
    def get_current_turn(self, scene_id: str) -> Optional[str]:
        """Get the character ID whose turn it is"""
        if scene_id in self.scene_turns:
            turn_data = self.scene_turns[scene_id]
            if turn_data["turn_order"]:
                current_idx = turn_data["current_turn"]
                return turn_data["turn_order"][current_idx]
        return None
    
    def advance_turn(self, scene_id: str) -> Optional[str]:
        """Advance to the next turn"""
        if scene_id not in self.scene_turns:
            return None
        
        turn_data = self.scene_turns[scene_id]
        if not turn_data["turn_order"]:
            return None
        
        turn_data["current_turn"] = (turn_data["current_turn"] + 1) % len(turn_data["turn_order"])
        
        # If we've cycled back to the first player, increment round
        if turn_data["current_turn"] == 0:
            turn_data["round_number"] += 1
        
        current_char_id = turn_data["turn_order"][turn_data["current_turn"]]
        logger.info(f"Advanced turn in scene {scene_id} to {current_char_id}")
        
        return current_char_id
    
    def get_turn_data(self, scene_id: str) -> Optional[Dict[str, Any]]:
        """Get turn data for a scene"""
        return self.scene_turns.get(scene_id)

class ActionQueue:
    """Manages queued actions to resolve concurrency issues"""
    
    def __init__(self):
        self.queues: Dict[str, deque] = defaultdict(deque)  # scene_id -> action queue
        self.processing: Set[str] = set()  # scenes currently processing actions
    
    async def add_action(self, scene_id: str, player_id: str, action: Dict[str, Any]):
        """Add an action to the queue"""
        action_data = {
            "player_id": player_id,
            "action": action,
            "timestamp": datetime.utcnow(),
            "id": str(uuid.uuid4())
        }
        
        self.queues[scene_id].append(action_data)
        logger.debug(f"Added action to queue for scene {scene_id}: {action['type']}")
    
    async def process_queue(self, scene_id: str, processor_func):
        """Process all queued actions for a scene"""
        if scene_id in self.processing:
            logger.debug(f"Scene {scene_id} already processing actions")
            return
        
        self.processing.add(scene_id)
        
        try:
            while self.queues[scene_id]:
                action_data = self.queues[scene_id].popleft()
                await processor_func(scene_id, action_data)
                
        except Exception as e:
            logger.error(f"Error processing action queue for scene {scene_id}: {e}")
        finally:
            self.processing.discard(scene_id)

class VotingManager:
    """Handles group decision making and voting"""
    
    def __init__(self):
        self.active_votes: Dict[str, Dict[str, Any]] = {}  # vote_id -> vote data
    
    async def start_vote(
        self,
        scene_id: str,
        question: str,
        options: List[str],
        eligible_voters: Set[str],
        voting_rule: str = "majority",
        timeout_seconds: int = 300
    ) -> str:
        """Start a new vote"""
        vote_id = str(uuid.uuid4())
        
        vote_data = {
            "vote_id": vote_id,
            "scene_id": scene_id,
            "question": question,
            "options": options,
            "eligible_voters": eligible_voters,
            "votes": {},  # player_id -> option_index
            "voting_rule": voting_rule,
            "created_at": datetime.utcnow(),
            "expires_at": datetime.utcnow() + timedelta(seconds=timeout_seconds),
            "is_complete": False,
            "result": None
        }
        
        self.active_votes[vote_id] = vote_data
        logger.info(f"Started vote {vote_id} in scene {scene_id}: {question}")
        
        return vote_id
    
    async def cast_vote(self, vote_id: str, player_id: str, option_index: int) -> bool:
        """Cast a vote"""
        if vote_id not in self.active_votes:
            return False
        
        vote_data = self.active_votes[vote_id]
        
        if (vote_data["is_complete"] or 
            player_id not in vote_data["eligible_voters"] or
            option_index >= len(vote_data["options"]) or
            datetime.utcnow() > vote_data["expires_at"]):
            return False
        
        vote_data["votes"][player_id] = option_index
        logger.info(f"Player {player_id} voted {option_index} on vote {vote_id}")
        
        # Check if vote is complete
        await self._check_vote_completion(vote_id)
        return True
    
    async def _check_vote_completion(self, vote_id: str):
        """Check if a vote is complete and determine result"""
        vote_data = self.active_votes[vote_id]
        
        if vote_data["is_complete"]:
            return
        
        total_eligible = len(vote_data["eligible_voters"])
        total_votes = len(vote_data["votes"])
        
        # Check if expired
        if datetime.utcnow() > vote_data["expires_at"]:
            vote_data["is_complete"] = True
            vote_data["result"] = "expired"
            return
        
        # Check completion based on voting rule
        if vote_data["voting_rule"] == "unanimous":
            if total_votes == total_eligible:
                # Check if all votes are the same
                if len(set(vote_data["votes"].values())) == 1:
                    vote_data["result"] = list(vote_data["votes"].values())[0]
                else:
                    vote_data["result"] = "no_consensus"
                vote_data["is_complete"] = True
                
        elif vote_data["voting_rule"] == "majority":
            # Simple majority
            if total_votes > total_eligible // 2:
                # Count votes
                vote_counts = defaultdict(int)
                for option in vote_data["votes"].values():
                    vote_counts[option] += 1
                
                # Find majority
                for option, count in vote_counts.items():
                    if count > total_eligible // 2:
                        vote_data["result"] = option
                        vote_data["is_complete"] = True
                        break
        
        if vote_data["is_complete"]:
            logger.info(f"Vote {vote_id} completed with result: {vote_data['result']}")
    
    def get_vote_status(self, vote_id: str) -> Optional[Dict[str, Any]]:
        """Get current status of a vote"""
        return self.active_votes.get(vote_id)

class MultiplayerManager:
    """Main multiplayer coordination system"""
    
    def __init__(self, connection_manager: ConnectionManager, game_state_manager: GameStateManager):
        self.connection_manager = connection_manager
        self.game_state_manager = game_state_manager
        self.turn_manager = TurnManager(None)  # Will be set when rules_engine is available
        self.action_queue = ActionQueue()
        self.voting_manager = VotingManager()
        self.rate_limiter = RateLimiter()
        self.ai_engine = None  # Will be set after initialization
        
        # Scene locks to prevent concurrent modifications
        self.scene_locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
    
    def set_rules_engine(self, rules_engine):
        """Set the rules engine (called after initialization)"""
        self.turn_manager = TurnManager(rules_engine)
    
    def set_ai_engine(self, ai_engine):
        """Set the AI engine (called after initialization)"""
        self.ai_engine = ai_engine
    
    async def handle_player_action(self, campaign_id: str, player_id: str, action: Dict[str, Any]):
        """Handle an action from a player"""
        
        # Rate limiting
        if not await self.rate_limiter.check_rate_limit(player_id):
            await self.connection_manager.send_to_player(campaign_id, player_id, {
                "type": "error",
                "message": "Rate limit exceeded. Please slow down."
            })
            return
        
        # Get campaign and validate player
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        if not campaign:
            return
        
        # Find player's current scene (scenes are now optional)
        current_scene = campaign.get_player_scene(player_id)
        
        # If no scene, handle at campaign level
        if not current_scene:
            logger.info(f"Player {player_id} taking action without active scene - handling at campaign level")
            await self._handle_campaign_level_action(campaign_id, player_id, action)
            return
        
        # Add action to queue for processing (scene-based)
        await self.action_queue.add_action(current_scene.id, player_id, action)
        
        # Process queue (this will handle concurrency)
        await self.action_queue.process_queue(
            current_scene.id,
            lambda scene_id, action_data: self._process_single_action(
                campaign_id, scene_id, action_data
            )
        )
    
    async def _handle_campaign_level_action(self, campaign_id: str, player_id: str, action: Dict[str, Any]):
        """Handle actions when player is not in a specific scene"""
        logger.info(f"Processing campaign-level action: {action.get('type', 'unknown')}")
        
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        player_chars = campaign.get_player_characters(player_id)
        char_name = player_chars[0].name if player_chars else f"Player {player_id}"
        
        action_type = action.get("type")
        
        if action_type == "chat":
            message = action.get("message", "").strip()
            if message:
                # Broadcast chat to all campaign players
                chat_message = {
                    "type": "chat",
                    "campaign_id": campaign_id,
                    "player_id": player_id,
                    "character_name": char_name,
                    "message": message,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
                await self.connection_manager.broadcast_to_campaign(campaign_id, chat_message)
                
                # Generate AI response for campaign-level chat
                await self._generate_campaign_ai_response(campaign_id, player_id, char_name, message, "chat")
        
        elif action_type == "game_action":
            action_description = action.get("description", "performs an action")
            
            # Broadcast the action to campaign
            game_action_message = {
                "type": "game_action",
                "campaign_id": campaign_id,
                "player_id": player_id,
                "action": action_description,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            await self.connection_manager.broadcast_to_campaign(campaign_id, game_action_message)
            
            # Generate AI response for campaign-level game action
            await self._generate_campaign_ai_response(campaign_id, player_id, char_name, action_description, "game_action")
        
        elif action_type == "dice_roll":
            # Handle dice rolls at campaign level
            dice_message = {
                "type": "dice_roll",
                "campaign_id": campaign_id,
                "player_id": player_id,
                "dice": action.get("dice", "d20"),
                "results": action.get("results", []),
                "total": action.get("total", 0),
                "reason": action.get("reason", ""),
                "timestamp": datetime.utcnow().isoformat()
            }
            
            await self.connection_manager.broadcast_to_campaign(campaign_id, dice_message)
        
        else:
            logger.warning(f"Unknown campaign-level action type: {action_type}")
    
    async def _generate_campaign_ai_response(self, campaign_id: str, player_id: str, char_name: str, player_input: str, action_type: str):
        """Generate AI DM response for campaign-level actions (no scene required)"""
        if not self.ai_engine:
            logger.warning("AI engine not available - cannot generate DM response")
            return
        
        try:
            logger.info(f"Generating campaign-level AI response for {action_type}: {player_input[:100]}...")
            
            campaign = await self.game_state_manager.get_campaign(campaign_id)
            
            # Build context for campaign-level AI response
            context = {
                "scene_description": "The party is exploring the campaign world",
                "scene_name": "Campaign World",
                "scene_type": "exploration",
                "player_list": [char.name for char in campaign.characters.values() if char.player_id],
                "recent_actions": f"{char_name}: {player_input}",
                "game_state": f"Campaign: {campaign.name}. {len(campaign.characters)} characters created.",
                "location": "Campaign World",
                "npc_name": "Dungeon Master",
                "npc_description": "The omniscient storyteller and arbiter of the adventure",
                "context": f"Player {char_name} said or did: {player_input}"
            }
            
            # Use narration template for campaign-level responses
            template_type = "narration"
            
            # Generate AI response
            ai_response = await self.ai_engine.generate_dm_response(
                template_type=template_type,
                player_input=player_input,
                context=context,
                target_player=None
            )
            
            if ai_response and ai_response.strip():
                # Send AI response to all campaign players
                dm_message = {
                    "type": "ai_response",
                    "campaign_id": campaign_id,
                    "response": ai_response.strip(),
                    "responding_to": player_input,
                    "responding_to_player": char_name,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
                await self.connection_manager.broadcast_to_campaign(campaign_id, dm_message)
                logger.info(f"Successfully generated campaign-level AI response")
                
            else:
                logger.warning(f"AI engine returned empty response for campaign {campaign_id}")
                
        except Exception as e:
            logger.error(f"Failed to generate campaign-level AI response: {e}")
            
            # Send error message to players
            error_message = {
                "type": "ai_response",
                "campaign_id": campaign_id,
                "response": "The Dungeon Master seems to be deep in thought and doesn't respond immediately. Perhaps try asking again?",
                "responding_to": player_input,
                "responding_to_player": char_name,
                "timestamp": datetime.utcnow().isoformat(),
                "is_error_fallback": True
            }
            
            await self.connection_manager.broadcast_to_campaign(campaign_id, error_message)
    
    async def _process_single_action(self, campaign_id: str, scene_id: str, action_data: Dict[str, Any]):
        """Process a single action from the queue"""
        async with self.scene_locks[scene_id]:
            
            player_id = action_data["player_id"]
            action = action_data["action"]
            
            # Get fresh campaign and scene data
            campaign = await self.game_state_manager.get_campaign(campaign_id)
            scene = campaign.scenes.get(scene_id)
            
            if not scene or not scene.is_active:
                return
            
            logger.info(f"Processing action in scene {scene_id}: {action.get('type', 'unknown')}")
            
            # Handle different action types
            action_type = action.get("type")
            
            if action_type == "chat":
                await self._handle_chat_action(campaign_id, scene, player_id, action)
            
            elif action_type == "game_action":
                await self._handle_game_action(campaign_id, scene, player_id, action)
            
            elif action_type == "dice_roll":
                await self._handle_dice_roll(campaign_id, scene, player_id, action)
            
            elif action_type == "vote":
                await self._handle_vote_action(campaign_id, scene, player_id, action)
            
            elif action_type == "whisper":
                await self._handle_whisper(campaign_id, scene, player_id, action)
            
            else:
                logger.warning(f"Unknown action type: {action_type}")
    
    async def _handle_chat_action(self, campaign_id: str, scene: Scene, player_id: str, action: Dict[str, Any]):
        """Handle chat messages"""
        message = action.get("message", "").strip()
        if not message:
            return
        
        # Get player character name
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        player_chars = campaign.get_player_characters(player_id)
        char_name = player_chars[0].name if player_chars else f"Player {player_id}"
        
        chat_message = {
            "type": "chat",
            "scene_id": scene.id,
            "player_id": player_id,
            "character_name": char_name,
            "message": message,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Broadcast to all players in the scene
        await self.connection_manager.send_to_scene(
            campaign_id, scene.id, chat_message, scene.player_ids
        )
        
        # Generate AI DM response for chat messages
        await self._generate_ai_response(campaign_id, scene, player_id, char_name, message, "chat")
    
    async def _handle_game_action(self, campaign_id: str, scene: Scene, player_id: str, action: Dict[str, Any]):
        """Handle game actions (movement, attacks, spells, etc.)"""
        action_description = action.get("description", "performs an action")
        
        # Get player character name
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        player_chars = campaign.get_player_characters(player_id)
        char_name = player_chars[0].name if player_chars else f"Player {player_id}"
        
        # Broadcast the action
        game_action_message = {
            "type": "game_action",
            "scene_id": scene.id,
            "player_id": player_id,
            "action": action_description,
            "timestamp": datetime.utcnow().isoformat(),
            "needs_dm_response": True
        }
        
        await self.connection_manager.send_to_scene(
            campaign_id, scene.id, game_action_message, scene.player_ids
        )
        
        # Generate AI DM response for game actions
        await self._generate_ai_response(campaign_id, scene, player_id, char_name, action_description, "game_action")
    
    async def _generate_ai_response(self, campaign_id: str, scene: Scene, player_id: str, char_name: str, player_input: str, action_type: str):
        """Generate AI DM response for player actions"""
        if not self.ai_engine:
            logger.warning("AI engine not available - cannot generate DM response")
            return
        
        try:
            logger.info(f"Generating AI response for {action_type} in scene {scene.id}: {player_input[:100]}...")
            
            # Build context for AI response
            campaign = await self.game_state_manager.get_campaign(campaign_id)
            
            # Get scene context
            context = {
                "scene_description": scene.description,
                "scene_name": scene.name,
                "scene_type": scene.scene_type.value,
                "player_list": [char.name for char in campaign.get_scene_characters(scene.id)],
                "recent_actions": f"{char_name}: {player_input}",
                "game_state": f"Active scene: {scene.name}. Players present: {len(scene.player_ids)}",
                "location": scene.name,
                "npc_name": "Dungeon Master",
                "npc_description": "The omniscient storyteller and arbiter of the adventure",
                "context": f"Player {char_name} said or did: {player_input}"
            }
            
            # Choose template type based on action
            if action_type == "chat":
                template_type = "narration"  # Chat messages get general narration responses
            else:
                template_type = "narration"  # Game actions also get narration for now
            
            # Generate AI response
            ai_response = await self.ai_engine.generate_dm_response(
                template_type=template_type,
                player_input=player_input,
                context=context,
                target_player=None
            )
            
            if ai_response and ai_response.strip():
                # Send AI response to all players in scene
                dm_message = {
                    "type": "ai_response",
                    "scene_id": scene.id,
                    "response": ai_response.strip(),
                    "responding_to": player_input,
                    "responding_to_player": char_name,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
                await self.connection_manager.send_to_scene(
                    campaign_id, scene.id, dm_message, scene.player_ids
                )
                
                logger.info(f"Successfully generated AI response for scene {scene.id}")
                
            else:
                logger.warning(f"AI engine returned empty response for scene {scene.id}")
                
        except Exception as e:
            logger.error(f"Failed to generate AI response for scene {scene.id}: {e}")
            
            # Send error message to players
            error_message = {
                "type": "ai_response", 
                "scene_id": scene.id,
                "response": "The Dungeon Master seems to be deep in thought and doesn't respond immediately. Perhaps try asking again?",
                "responding_to": player_input,
                "responding_to_player": char_name,
                "timestamp": datetime.utcnow().isoformat(),
                "is_error_fallback": True
            }
            
            await self.connection_manager.send_to_scene(
                campaign_id, scene.id, error_message, scene.player_ids
            )
    
    async def _handle_dice_roll(self, campaign_id: str, scene: Scene, player_id: str, action: Dict[str, Any]):
        """Handle dice rolls"""
        dice_type = action.get("dice", "d20")
        count = action.get("count", 1)
        modifier = action.get("modifier", 0)
        reason = action.get("reason", "")
        
        # Parse dice notation (e.g., "d20", "2d6")
        if dice_type.startswith("d"):
            sides = int(dice_type[1:])
        else:
            sides = 20
        
        # Roll dice (would use rules engine)
        results = []
        total = 0
        for _ in range(count):
            roll = 1  # Placeholder - would use actual dice rolling
            results.append(roll)
            total += roll
        
        total += modifier
        
        dice_message = {
            "type": "dice_roll",
            "scene_id": scene.id,
            "player_id": player_id,
            "dice": dice_type,
            "count": count,
            "modifier": modifier,
            "results": results,
            "total": total,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.connection_manager.send_to_scene(
            campaign_id, scene.id, dice_message, scene.player_ids
        )
    
    async def _handle_vote_action(self, campaign_id: str, scene: Scene, player_id: str, action: Dict[str, Any]):
        """Handle voting actions"""
        vote_action = action.get("action")  # "start" or "cast"
        
        if vote_action == "start":
            question = action.get("question", "")
            options = action.get("options", [])
            
            if question and options:
                vote_id = await self.voting_manager.start_vote(
                    scene.id, question, options, scene.player_ids
                )
                
                vote_message = {
                    "type": "vote_started",
                    "scene_id": scene.id,
                    "vote_id": vote_id,
                    "question": question,
                    "options": options,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
                await self.connection_manager.send_to_scene(
                    campaign_id, scene.id, vote_message, scene.player_ids
                )
        
        elif vote_action == "cast":
            vote_id = action.get("vote_id")
            option = action.get("option")
            
            if vote_id is not None and option is not None:
                success = await self.voting_manager.cast_vote(vote_id, player_id, option)
                
                if success:
                    vote_status = self.voting_manager.get_vote_status(vote_id)
                    
                    status_message = {
                        "type": "vote_update",
                        "scene_id": scene.id,
                        "vote_id": vote_id,
                        "vote_status": vote_status,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    
                    await self.connection_manager.send_to_scene(
                        campaign_id, scene.id, status_message, scene.player_ids
                    )
    
    async def _handle_whisper(self, campaign_id: str, scene: Scene, player_id: str, action: Dict[str, Any]):
        """Handle whisper/private messages"""
        target_player = action.get("target_player")
        message = action.get("message", "").strip()
        
        if target_player and message and target_player in scene.player_ids:
            
            whisper_message = {
                "type": "whisper",
                "scene_id": scene.id,
                "from_player": player_id,
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            # Send to target player
            await self.connection_manager.send_to_player(
                campaign_id, target_player, whisper_message
            )
            
            # Send confirmation to sender
            confirmation = {
                "type": "whisper_sent",
                "scene_id": scene.id,
                "to_player": target_player,
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            await self.connection_manager.send_to_player(
                campaign_id, player_id, confirmation
            )
    
    async def create_scene(
        self, 
        campaign_id: str, 
        name: str, 
        description: str, 
        scene_type: SceneType,
        player_ids: List[str],
        dm_id: str
    ) -> str:
        """Create a new scene and notify players"""
        
        scene_id = await self.game_state_manager.create_scene(
            campaign_id, name, description, scene_type, player_ids
        )
        
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        scene = campaign.scenes[scene_id]
        
        # Initialize turn management
        self.turn_manager.initialize_scene_turns(scene, campaign.characters)
        
        # Notify players
        scene_message = {
            "type": "scene_created",
            "scene_id": scene_id,
            "name": name,
            "description": description,
            "scene_type": scene_type.value,
            "participants": list(player_ids),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        for player_id in player_ids:
            await self.connection_manager.send_to_player(
                campaign_id, player_id, scene_message
            )
        
        logger.info(f"Created scene {scene_id} with {len(player_ids)} players")
        return scene_id
    
    async def end_scene(self, campaign_id: str, scene_id: str):
        """End a scene"""
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        scene = campaign.scenes.get(scene_id)
        
        if scene:
            scene.is_active = False
            await self.game_state_manager.update_campaign(campaign)
            
            # Clean up turn data
            self.scene_turns.pop(scene_id, None)
            
            # Notify players
            end_message = {
                "type": "scene_ended",
                "scene_id": scene_id,
                "timestamp": datetime.utcnow().isoformat()
            }
            
            await self.connection_manager.send_to_scene(
                campaign_id, scene_id, end_message, scene.player_ids
            )
    
    async def get_scene_status(self, campaign_id: str, scene_id: str) -> Dict[str, Any]:
        """Get current status of a scene"""
        campaign = await self.game_state_manager.get_campaign(campaign_id)
        scene = campaign.scenes.get(scene_id)
        
        if not scene:
            return {}
        
        turn_data = self.turn_manager.get_turn_data(scene_id)
        connected_players = self.connection_manager.get_connected_players(campaign_id)
        
        return {
            "scene_id": scene_id,
            "name": scene.name,
            "description": scene.description,
            "scene_type": scene.scene_type.value,
            "is_active": scene.is_active,
            "participants": list(scene.player_ids),
            "connected_participants": list(scene.player_ids & connected_players),
            "turn_data": turn_data,
            "created_at": scene.created_at.isoformat(),
            "last_activity": scene.last_activity.isoformat()
        }