"""
Game State Management System
Handles campaigns, parties, scenes, characters, NPCs, and world state
"""

import asyncio
import logging
from typing import Dict, List, Optional, Set, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
import json
import uuid
from dateutil import parser as date_parser

logger = logging.getLogger(__name__)

class CharacterClass(Enum):
    FIGHTER = "Fighter"
    WIZARD = "Wizard" 
    CLERIC = "Cleric"
    ROGUE = "Rogue"
    RANGER = "Ranger"
    PALADIN = "Paladin"
    BARBARIAN = "Barbarian"
    BARD = "Bard"
    DRUID = "Druid"
    MONK = "Monk"
    SORCERER = "Sorcerer"
    WARLOCK = "Warlock"

class Race(Enum):
    HUMAN = "Human"
    ELF = "Elf"
    DWARF = "Dwarf"
    HALFLING = "Halfling"
    DRAGONBORN = "Dragonborn"
    GNOME = "Gnome"
    HALF_ELF = "Half-Elf"
    HALF_ORC = "Half-Orc"
    TIEFLING = "Tiefling"

class SceneType(Enum):
    EXPLORATION = "exploration"
    COMBAT = "combat"
    SOCIAL = "social"
    PUZZLE = "puzzle"
    TRAVEL = "travel"

@dataclass
class Ability:
    name: str
    description: str
    uses_remaining: int = 0
    max_uses: int = 0
    recharge_on: str = "long_rest"  # "short_rest", "long_rest", "per_day"

@dataclass
class Item:
    name: str
    description: str
    quantity: int = 1
    value_gp: int = 0
    weight: float = 0.0
    magical: bool = False
    equipped: bool = False
    attunement_required: bool = False
    item_type: str = "misc"  # "weapon", "armor", "consumable", "misc"

@dataclass
class Condition:
    name: str
    description: str
    duration_rounds: int = -1  # -1 = indefinite
    source: str = ""
    level: int = 1

@dataclass
class Stats:
    """Character statistics"""
    strength: int = 10
    dexterity: int = 10
    constitution: int = 10
    intelligence: int = 10
    wisdom: int = 10
    charisma: int = 10
    
    def get_modifier(self, stat_name: str) -> int:
        """Get ability modifier for a stat"""
        stat_value = getattr(self, stat_name.lower())
        return (stat_value - 10) // 2

@dataclass
class Character:
    """Player or NPC character"""
    id: str
    name: str
    race: Race
    character_class: CharacterClass
    level: int = 1
    
    # Core stats
    stats: Stats = field(default_factory=Stats)
    max_hp: int = 10
    current_hp: int = 10
    armor_class: int = 10
    speed: int = 30
    
    # Character details
    background: str = ""
    alignment: str = "Neutral"
    personality: str = ""
    backstory: str = ""
    
    # Game state
    experience_points: int = 0
    inspiration: bool = False
    death_saves_successes: int = 0
    death_saves_failures: int = 0
    
    # Equipment and abilities
    inventory: List[Item] = field(default_factory=list)
    abilities: List[Ability] = field(default_factory=list)
    conditions: List[Condition] = field(default_factory=list)
    
    # Knowledge tracking
    known_information: Set[str] = field(default_factory=set)
    secret_knowledge: Dict[str, str] = field(default_factory=dict)
    
    # Player-specific (None for NPCs)
    player_id: Optional[str] = None
    
    def is_alive(self) -> bool:
        """Check if character is alive"""
        return self.current_hp > 0 or self.death_saves_failures < 3
    
    def is_conscious(self) -> bool:
        """Check if character is conscious"""
        return self.current_hp > 0
    
    def add_condition(self, condition: Condition):
        """Add a condition to the character"""
        # Remove existing condition with same name
        self.conditions = [c for c in self.conditions if c.name != condition.name]
        self.conditions.append(condition)
    
    def remove_condition(self, condition_name: str):
        """Remove a condition from the character"""
        self.conditions = [c for c in self.conditions if c.name != condition_name]
    
    def has_condition(self, condition_name: str) -> bool:
        """Check if character has a specific condition"""
        return any(c.name == condition_name for c in self.conditions)
    
    def get_carrying_capacity(self) -> float:
        """Calculate carrying capacity based on strength"""
        return self.stats.strength * 15
    
    def get_current_weight(self) -> float:
        """Calculate current weight carried"""
        return sum(item.weight * item.quantity for item in self.inventory)

@dataclass
class Location:
    """A location in the game world"""
    id: str
    name: str
    description: str
    location_type: str = "generic"  # "town", "dungeon", "wilderness", "building"
    connections: List[str] = field(default_factory=list)  # Connected location IDs
    npcs: List[str] = field(default_factory=list)  # NPC IDs present
    items: List[Item] = field(default_factory=list)  # Items available
    secrets: Dict[str, str] = field(default_factory=dict)  # Hidden information
    encounter_chance: float = 0.1  # Chance of random encounter

@dataclass 
class Quest:
    """A quest or mission"""
    id: str
    title: str
    description: str
    giver: str = ""  # NPC who gave the quest
    status: str = "active"  # "active", "completed", "failed", "paused"
    objectives: List[str] = field(default_factory=list)
    completed_objectives: List[str] = field(default_factory=list)
    rewards: Dict[str, Any] = field(default_factory=dict)
    notes: str = ""

@dataclass
class Scene:
    """A scene where gameplay happens"""
    id: str
    campaign_id: str
    name: str
    description: str
    scene_type: SceneType
    location_id: Optional[str] = None
    
    # Participants
    player_ids: Set[str] = field(default_factory=set)
    npc_ids: Set[str] = field(default_factory=set)
    
    # Scene state  
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_activity: datetime = field(default_factory=datetime.utcnow)
    
    # Turn management
    turn_order: List[str] = field(default_factory=list)  # Character IDs
    current_turn: int = 0
    round_number: int = 1
    
    # Scene-specific data
    scene_data: Dict[str, Any] = field(default_factory=dict)
    
    def get_current_character_id(self) -> Optional[str]:
        """Get the ID of the character whose turn it is"""
        if self.turn_order and 0 <= self.current_turn < len(self.turn_order):
            return self.turn_order[self.current_turn]
        return None
    
    def advance_turn(self):
        """Advance to next turn"""
        if self.turn_order:
            self.current_turn = (self.current_turn + 1) % len(self.turn_order)
            if self.current_turn == 0:  # Completed a full round
                self.round_number += 1
    
    def add_participant(self, character_id: str, is_player: bool = True):
        """Add a participant to the scene"""
        if is_player:
            self.player_ids.add(character_id)
        else:
            self.npc_ids.add(character_id)
        
        # Add to turn order if not already present
        if character_id not in self.turn_order:
            self.turn_order.append(character_id)

@dataclass
class Party:
    """A group of player characters"""
    id: str
    campaign_id: str
    name: str
    player_ids: Set[str] = field(default_factory=set)
    current_scene_id: Optional[str] = None
    shared_inventory: List[Item] = field(default_factory=list)
    shared_gold: int = 0
    reputation: Dict[str, int] = field(default_factory=dict)  # Faction reputation

@dataclass
class Campaign:
    """A complete D&D campaign"""
    id: str
    name: str
    description: str
    dm_id: str
    
    # World state
    characters: Dict[str, Character] = field(default_factory=dict)  # All characters
    locations: Dict[str, Location] = field(default_factory=dict)
    quests: Dict[str, Quest] = field(default_factory=dict)
    parties: Dict[str, Party] = field(default_factory=dict)
    scenes: Dict[str, Scene] = field(default_factory=dict)
    
    # Global state
    current_date: str = "Day 1"
    world_events: List[Dict[str, Any]] = field(default_factory=list)
    global_flags: Dict[str, bool] = field(default_factory=dict)
    
    # Campaign settings
    house_rules: Dict[str, Any] = field(default_factory=dict)
    content_rating: str = "PG-13"
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_played: datetime = field(default_factory=datetime.utcnow)
    is_active: bool = True
    
    def get_player_characters(self, player_id: str) -> List[Character]:
        """Get all characters belonging to a player"""
        return [char for char in self.characters.values() if char.player_id == player_id]
    
    def get_party_by_player(self, player_id: str) -> Optional[Party]:
        """Get the party a player belongs to"""
        for party in self.parties.values():
            if player_id in party.player_ids:
                return party
        return None
    
    def get_active_scenes(self) -> List[Scene]:
        """Get all currently active scenes"""
        return [scene for scene in self.scenes.values() if scene.is_active]
    
    def get_player_scene(self, player_id: str) -> Optional[Scene]:
        """Get the scene a player is currently in"""
        for scene in self.scenes.values():
            if scene.is_active and player_id in scene.player_ids:
                return scene
        return None
    
    def get_scene_characters(self, scene_id: str) -> List[Character]:
        """Get all characters in a specific scene"""
        scene = self.scenes.get(scene_id)
        if not scene:
            return []
        
        characters = []
        # Add player characters
        for player_id in scene.player_ids:
            player_chars = self.get_player_characters(player_id)
            characters.extend(player_chars)
        
        # Add NPCs
        for npc_id in scene.npc_ids:
            if npc_id in self.characters:
                characters.append(self.characters[npc_id])
        
        return characters
    
    async def get_player_view(self, player_id: str) -> Dict[str, Any]:
        """Get a filtered view of the campaign for a specific player"""
        player_characters = self.get_player_characters(player_id)
        party = self.get_party_by_player(player_id)
        current_scene = self.get_player_scene(player_id)
        
        # Filter information based on what the player should know
        visible_locations = {}
        for loc_id, location in self.locations.items():
            # Only include locations the player has visited or heard about
            if any(loc_id in char.known_information for char in player_characters):
                # Create filtered location without secrets
                visible_locations[loc_id] = {
                    "id": location.id,
                    "name": location.name,
                    "description": location.description,
                    "location_type": location.location_type,
                    "connections": location.connections
                }
        
        # Filter quests to only those the player knows about
        visible_quests = {}
        for quest_id, quest in self.quests.items():
            if any(quest_id in char.known_information for char in player_characters):
                visible_quests[quest_id] = asdict(quest)
        
        return {
            "campaign_info": {
                "id": self.id,
                "name": self.name,
                "description": self.description,
                "current_date": self.current_date
            },
            "characters": [asdict(char) for char in player_characters],
            "party": asdict(party) if party else None,
            "current_scene": asdict(current_scene) if current_scene else None,
            "locations": visible_locations,
            "quests": visible_quests,
            "last_played": self.last_played.isoformat()
        }

class Player:
    """Represents a player in the system"""
    
    def __init__(self, player_id: str, username: str, email: str = ""):
        self.player_id = player_id
        self.username = username
        self.email = email
        self.created_at = datetime.utcnow()
        self.last_seen = datetime.utcnow()
        self.campaigns: Set[str] = set()
        self.preferences: Dict[str, Any] = {}
        self.is_active = True

def convert_datetime_strings(data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert datetime strings back to datetime objects"""
    if isinstance(data, dict):
        for key, value in data.items():
            if key in ['created_at', 'last_played', 'last_activity'] and isinstance(value, str):
                try:
                    data[key] = date_parser.parse(value)
                except Exception as e:
                    logger.warning(f"Failed to parse datetime {value}: {e}")
                    data[key] = datetime.utcnow()
            elif isinstance(value, dict):
                data[key] = convert_datetime_strings(value)
            elif isinstance(value, list):
                data[key] = [convert_datetime_strings(item) if isinstance(item, dict) else item for item in value]
    return data

def reconstruct_objects_from_dict(campaign_dict: Dict[str, Any]) -> Campaign:
    """Reconstruct Campaign object from dictionary, handling complex nested objects"""
    try:
        # Convert datetime strings
        campaign_dict = convert_datetime_strings(campaign_dict)
        
        # Handle sets (which become lists in JSON)
        if 'player_ids' in campaign_dict:
            for party_data in campaign_dict.get('parties', {}).values():
                if isinstance(party_data.get('player_ids'), list):
                    party_data['player_ids'] = set(party_data['player_ids'])
        
        # Reconstruct scenes
        scenes = {}
        for scene_id, scene_data in campaign_dict.get('scenes', {}).items():
            if isinstance(scene_data, dict):
                # Convert sets
                if isinstance(scene_data.get('player_ids'), list):
                    scene_data['player_ids'] = set(scene_data['player_ids'])
                if isinstance(scene_data.get('npc_ids'), list):
                    scene_data['npc_ids'] = set(scene_data['npc_ids'])
                
                # Convert enums
                if 'scene_type' in scene_data and isinstance(scene_data['scene_type'], str):
                    scene_data['scene_type'] = SceneType(scene_data['scene_type'])
                
                # Convert datetime fields
                scene_data = convert_datetime_strings(scene_data)
                
                scenes[scene_id] = Scene(**scene_data)
        
        # Reconstruct characters
        characters = {}
        for char_id, char_data in campaign_dict.get('characters', {}).items():
            if isinstance(char_data, dict):
                # Convert enums
                if 'race' in char_data and isinstance(char_data['race'], str):
                    char_data['race'] = Race(char_data['race'])
                if 'character_class' in char_data and isinstance(char_data['character_class'], str):
                    char_data['character_class'] = CharacterClass(char_data['character_class'])
                
                # Convert sets
                if isinstance(char_data.get('known_information'), list):
                    char_data['known_information'] = set(char_data['known_information'])
                
                # Convert nested objects
                if 'stats' in char_data and isinstance(char_data['stats'], dict):
                    char_data['stats'] = Stats(**char_data['stats'])
                
                # Convert items
                if 'inventory' in char_data:
                    items = []
                    for item_data in char_data['inventory']:
                        if isinstance(item_data, dict):
                            items.append(Item(**item_data))
                        else:
                            items.append(item_data)
                    char_data['inventory'] = items
                
                # Convert abilities  
                if 'abilities' in char_data:
                    abilities = []
                    for ability_data in char_data['abilities']:
                        if isinstance(ability_data, dict):
                            abilities.append(Ability(**ability_data))
                        else:
                            abilities.append(ability_data)
                    char_data['abilities'] = abilities
                
                # Convert conditions
                if 'conditions' in char_data:
                    conditions = []
                    for condition_data in char_data['conditions']:
                        if isinstance(condition_data, dict):
                            conditions.append(Condition(**condition_data))
                        else:
                            conditions.append(condition_data)
                    char_data['conditions'] = conditions
                
                characters[char_id] = Character(**char_data)
        
        # Reconstruct locations
        locations = {}
        for loc_id, loc_data in campaign_dict.get('locations', {}).items():
            if isinstance(loc_data, dict):
                # Convert items
                if 'items' in loc_data:
                    items = []
                    for item_data in loc_data['items']:
                        if isinstance(item_data, dict):
                            items.append(Item(**item_data))
                        else:
                            items.append(item_data)
                    loc_data['items'] = items
                
                locations[loc_id] = Location(**loc_data)
        
        # Reconstruct quests
        quests = {}
        for quest_id, quest_data in campaign_dict.get('quests', {}).items():
            if isinstance(quest_data, dict):
                quests[quest_id] = Quest(**quest_data)
        
        # Reconstruct parties
        parties = {}
        for party_id, party_data in campaign_dict.get('parties', {}).items():
            if isinstance(party_data, dict):
                if isinstance(party_data.get('player_ids'), list):
                    party_data['player_ids'] = set(party_data['player_ids'])
                
                # Convert items
                if 'shared_inventory' in party_data:
                    items = []
                    for item_data in party_data['shared_inventory']:
                        if isinstance(item_data, dict):
                            items.append(Item(**item_data))
                        else:
                            items.append(item_data)
                    party_data['shared_inventory'] = items
                
                parties[party_id] = Party(**party_data)
        
        # Create campaign with reconstructed objects
        campaign = Campaign(
            id=campaign_dict['id'],
            name=campaign_dict['name'],
            description=campaign_dict['description'],
            dm_id=campaign_dict['dm_id'],
            characters=characters,
            locations=locations,
            quests=quests,
            parties=parties,
            scenes=scenes,
            current_date=campaign_dict.get('current_date', 'Day 1'),
            world_events=campaign_dict.get('world_events', []),
            global_flags=campaign_dict.get('global_flags', {}),
            house_rules=campaign_dict.get('house_rules', {}),
            content_rating=campaign_dict.get('content_rating', 'PG-13'),
            created_at=campaign_dict['created_at'],
            last_played=campaign_dict['last_played'],
            is_active=campaign_dict.get('is_active', True)
        )
        
        return campaign
        
    except Exception as e:
        logger.error(f"Failed to reconstruct campaign from dict: {e}")
        raise

class GameStateManager:
    """Manages all game state including campaigns, characters, and world data"""
    
    def __init__(self, storage_manager):
        self.storage_manager = storage_manager
        self.campaigns: Dict[str, Campaign] = {}
        self.players: Dict[str, Player] = {}
        self._lock = asyncio.Lock()
    
    async def initialize(self):
        """Initialize the game state manager"""
        logger.info("Initializing Game State Manager")
        await self._load_campaigns()
        await self._load_players()
    
    async def _load_campaigns(self):
        """Load campaigns from storage"""
        try:
            campaigns_data = await self.storage_manager.load("campaigns")
            if campaigns_data:
                for campaign_data in campaigns_data:
                    try:
                        campaign = reconstruct_objects_from_dict(campaign_data)
                        self.campaigns[campaign.id] = campaign
                    except Exception as e:
                        logger.error(f"Failed to load campaign {campaign_data.get('id', 'unknown')}: {e}")
                        continue
                
                logger.info(f"Loaded {len(self.campaigns)} campaigns")
        except Exception as e:
            logger.warning(f"Could not load campaigns: {e}")
    
    async def _load_players(self):
        """Load players from storage"""  
        try:
            players_data = await self.storage_manager.load("players")
            if players_data:
                for player_data in players_data:
                    try:
                        # Convert datetime strings for players
                        if 'created_at' in player_data and isinstance(player_data['created_at'], str):
                            player_data['created_at'] = date_parser.parse(player_data['created_at'])
                        if 'last_seen' in player_data and isinstance(player_data['last_seen'], str):
                            player_data['last_seen'] = date_parser.parse(player_data['last_seen'])
                        
                        # Convert campaigns list to set
                        if isinstance(player_data.get('campaigns'), list):
                            player_data['campaigns'] = set(player_data['campaigns'])
                        
                        player = Player(
                            player_id=player_data['player_id'],
                            username=player_data['username'],
                            email=player_data.get('email', '')
                        )
                        player.created_at = player_data.get('created_at', datetime.utcnow())
                        player.last_seen = player_data.get('last_seen', datetime.utcnow())
                        player.campaigns = player_data.get('campaigns', set())
                        player.preferences = player_data.get('preferences', {})
                        player.is_active = player_data.get('is_active', True)
                        
                        self.players[player.player_id] = player
                    except Exception as e:
                        logger.error(f"Failed to load player {player_data.get('player_id', 'unknown')}: {e}")
                        continue
                        
                logger.info(f"Loaded {len(self.players)} players")
        except Exception as e:
            logger.warning(f"Could not load players: {e}")
    
    async def create_campaign(self, name: str, description: str, dm_id: str) -> str:
        """Create a new campaign"""
        async with self._lock:
            campaign_id = str(uuid.uuid4())
            campaign = Campaign(
                id=campaign_id,
                name=name,
                description=description,
                dm_id=dm_id
            )
            self.campaigns[campaign_id] = campaign
            
            # Add sample content
            await self._add_sample_content(campaign)
            
            # Add the DM to the campaign
            if dm_id in self.players:
                self.players[dm_id].campaigns.add(campaign_id)
            
            await self._save_campaigns()
            await self._save_players()
            
            logger.info(f"Created campaign: {name} (ID: {campaign_id})")
            return campaign_id
    
    async def get_campaign(self, campaign_id: str) -> Optional[Campaign]:
        """Get a campaign by ID"""
        return self.campaigns.get(campaign_id)
    
    async def update_campaign(self, campaign: Campaign):
        """Update a campaign"""
        async with self._lock:
            self.campaigns[campaign.id] = campaign
            campaign.last_played = datetime.utcnow()
            await self._save_campaigns()
    
    async def create_character(
        self,
        campaign_id: str,
        player_id: str,
        name: str,
        race: Race,
        character_class: CharacterClass,
        **kwargs
    ) -> str:
        """Create a new character"""
        async with self._lock:
            campaign = self.campaigns.get(campaign_id)
            if not campaign:
                raise ValueError(f"Campaign not found: {campaign_id}")
            
            character_id = str(uuid.uuid4())
            character = Character(
                id=character_id,
                name=name,
                race=race,
                character_class=character_class,
                player_id=player_id,
                **kwargs
            )
            
            campaign.characters[character_id] = character
            await self._save_campaigns()
            
            logger.info(f"Created character: {name} for player {player_id}")
            return character_id
    
    async def create_scene(
        self,
        campaign_id: str,
        name: str,
        description: str,
        scene_type: SceneType,
        player_ids: List[str]
    ) -> str:
        """Create a new scene"""
        async with self._lock:
            campaign = self.campaigns.get(campaign_id)
            if not campaign:
                raise ValueError(f"Campaign not found: {campaign_id}")
            
            scene_id = str(uuid.uuid4())
            scene = Scene(
                id=scene_id,
                campaign_id=campaign_id,
                name=name,
                description=description,
                scene_type=scene_type,
                player_ids=set(player_ids)
            )
            
            campaign.scenes[scene_id] = scene
            await self._save_campaigns()
            
            logger.info(f"Created scene: {name} in campaign {campaign_id}")
            return scene_id
    
    async def add_player_to_campaign(self, player_id: str, campaign_id: str):
        """Add a player to a campaign"""
        async with self._lock:
            campaign = self.campaigns.get(campaign_id)
            if not campaign:
                raise ValueError(f"Campaign not found: {campaign_id}")
            
            # Ensure player exists
            if player_id not in self.players:
                raise ValueError(f"Player not found: {player_id}")
            
            self.players[player_id].campaigns.add(campaign_id)
            await self._save_players()
            
            logger.info(f"Added player {player_id} to campaign {campaign_id}")
    
    async def _add_sample_content(self, campaign: Campaign):
        """Add sample locations, NPCs, and quests to a new campaign"""
        
        # Sample locations
        tavern_id = str(uuid.uuid4())
        campaign.locations[tavern_id] = Location(
            id=tavern_id,
            name="The Prancing Pony",
            description="A cozy tavern with warm lighting and the scent of hearty stew. The common room bustles with locals sharing tales and travelers seeking rest.",
            location_type="tavern",
            npcs=[],
            encounter_chance=0.0
        )
        
        forest_id = str(uuid.uuid4())
        campaign.locations[forest_id] = Location(
            id=forest_id,
            name="Whispering Woods",
            description="Dense woodland where ancient trees tower overhead and mysterious sounds echo through the undergrowth.",
            location_type="wilderness",
            connections=[tavern_id],
            encounter_chance=0.3
        )
        
        # Sample quest
        quest_id = str(uuid.uuid4())
        campaign.quests[quest_id] = Quest(
            id=quest_id,
            title="Missing Merchant",
            description="A local merchant named Gareth hasn't returned from his trip to the Whispering Woods. His wife is worried and offering a reward for his safe return.",
            giver="Innkeeper at The Prancing Pony",
            objectives=["Find Gareth in the Whispering Woods", "Ensure his safe return"],
            rewards={"gold": 50, "reputation": {"local": 1}}
        )
    
    async def _save_campaigns(self):
        """Save campaigns to storage"""
        campaigns_data = []
        for campaign in self.campaigns.values():
            # Convert to dict, handling special types
            campaign_dict = asdict(campaign)
            # Convert datetime objects to ISO strings
            campaign_dict["created_at"] = campaign.created_at.isoformat()
            campaign_dict["last_played"] = campaign.last_played.isoformat()
            campaigns_data.append(campaign_dict)
        
        await self.storage_manager.save("campaigns", campaigns_data)
    
    async def _save_players(self):
        """Save players to storage"""
        players_data = []
        for player in self.players.values():
            player_dict = {
                "player_id": player.player_id,
                "username": player.username,
                "email": player.email,
                "created_at": player.created_at.isoformat(),
                "last_seen": player.last_seen.isoformat(),
                "campaigns": list(player.campaigns),
                "preferences": player.preferences,
                "is_active": player.is_active
            }
            players_data.append(player_dict)
        
        await self.storage_manager.save("players", players_data)
    
    async def create_player(self, username: str, email: str = "") -> str:
        """Create a new player"""
        async with self._lock:
            # Check if player already exists
            for existing_player in self.players.values():
                if existing_player.username == username:
                    logger.info(f"Player {username} already exists, returning existing ID")
                    return existing_player.player_id
            
            player_id = str(uuid.uuid4())
            player = Player(player_id, username, email)
            self.players[player_id] = player
            await self._save_players()
            
            logger.info(f"Created player: {username} (ID: {player_id})")
            return player_id
    
    async def get_player(self, player_id: str) -> Optional<Player]:
        """Get a player by ID"""
        return self.players.get(player_id)