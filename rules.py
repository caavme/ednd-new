"""
D&D 5e Rules Engine
Handles dice rolling, skill checks, combat mechanics, and rule adjudication
"""

import random
import logging
from typing import Dict, List, Optional, Tuple, Any
from enum import Enum
from dataclasses import dataclass
import re

logger = logging.getLogger(__name__)

class AdvantageType(Enum):
    NORMAL = "normal"
    ADVANTAGE = "advantage" 
    DISADVANTAGE = "disadvantage"

class DamageType(Enum):
    BLUDGEONING = "bludgeoning"
    PIERCING = "piercing"
    SLASHING = "slashing"
    FIRE = "fire"
    COLD = "cold"
    LIGHTNING = "lightning"
    THUNDER = "thunder"
    ACID = "acid"
    POISON = "poison"
    NECROTIC = "necrotic"
    RADIANT = "radiant"
    PSYCHIC = "psychic"
    FORCE = "force"

@dataclass
class DiceRoll:
    """Represents a dice roll with all its components"""
    dice_count: int
    dice_sides: int
    modifier: int = 0
    advantage_type: AdvantageType = AdvantageType.NORMAL
    results: List[int] = None
    total: int = 0
    critical: bool = False
    
    def __post_init__(self):
        if self.results is None:
            self.results = []

@dataclass
class AttackResult:
    """Result of an attack roll"""
    attack_roll: DiceRoll
    damage_rolls: List[DiceRoll]
    hit: bool
    critical: bool
    total_damage: int
    damage_types: List[DamageType]

class RulesEngine:
    """D&D 5e rules engine for dice rolling and game mechanics"""
    
    def __init__(self):
        self.random = random.Random()
        
        # Proficiency bonus by level
        self.proficiency_by_level = {
            1: 2, 2: 2, 3: 2, 4: 2,
            5: 3, 6: 3, 7: 3, 8: 3,
            9: 4, 10: 4, 11: 4, 12: 4,
            13: 5, 14: 5, 15: 5, 16: 5,
            17: 6, 18: 6, 19: 6, 20: 6
        }
    
    def roll_dice(
        self, 
        sides: int, 
        count: int = 1, 
        modifier: int = 0,
        advantage_type: AdvantageType = AdvantageType.NORMAL
    ) -> DiceRoll:
        """Roll dice with optional advantage/disadvantage"""
        
        roll = DiceRoll(
            dice_count=count,
            dice_sides=sides,
            modifier=modifier,
            advantage_type=advantage_type
        )
        
        if advantage_type == AdvantageType.ADVANTAGE:
            # Roll twice, take higher
            results1 = [self.random.randint(1, sides) for _ in range(count)]
            results2 = [self.random.randint(1, sides) for _ in range(count)]
            
            total1 = sum(results1)
            total2 = sum(results2)
            
            if total1 >= total2:
                roll.results = results1
                roll.total = total1 + modifier
            else:
                roll.results = results2
                roll.total = total2 + modifier
                
        elif advantage_type == AdvantageType.DISADVANTAGE:
            # Roll twice, take lower
            results1 = [self.random.randint(1, sides) for _ in range(count)]
            results2 = [self.random.randint(1, sides) for _ in range(count)]
            
            total1 = sum(results1)
            total2 = sum(results2)
            
            if total1 <= total2:
                roll.results = results1
                roll.total = total1 + modifier
            else:
                roll.results = results2
                roll.total = total2 + modifier
        else:
            # Normal roll
            roll.results = [self.random.randint(1, sides) for _ in range(count)]
            roll.total = sum(roll.results) + modifier
        
        # Check for critical (natural 20 on d20)
        if sides == 20 and count == 1 and max(roll.results) == 20:
            roll.critical = True
        
        logger.debug(f"Rolled {count}d{sides}+{modifier}: {roll.results} = {roll.total}")
        return roll
    
    def parse_dice_notation(self, dice_string: str) -> Tuple[int, int, int]:
        """Parse dice notation like '2d6+3' into (count, sides, modifier)"""
        dice_string = dice_string.lower().strip()
        
        # Match patterns like: d20, 1d20, 2d6+3, 1d8-1
        pattern = r'^(\d*)d(\d+)([+-]\d+)?$'
        match = re.match(pattern, dice_string)
        
        if not match:
            raise ValueError(f"Invalid dice notation: {dice_string}")
        
        count_str, sides_str, modifier_str = match.groups()
        
        count = int(count_str) if count_str else 1
        sides = int(sides_str)
        modifier = int(modifier_str) if modifier_str else 0
        
        return count, sides, modifier
    
    def roll_from_notation(
        self, 
        dice_string: str, 
        advantage_type: AdvantageType = AdvantageType.NORMAL
    ) -> DiceRoll:
        """Roll dice from string notation like '2d6+3'"""
        count, sides, modifier = self.parse_dice_notation(dice_string)
        return self.roll_dice(sides, count, modifier, advantage_type)
    
    def ability_check(
        self,
        ability_score: int,
        proficiency_bonus: int = 0,
        advantage_type: AdvantageType = AdvantageType.NORMAL,
        dc: Optional[int] = None
    ) -> Tuple[DiceRoll, bool]:
        """Perform an ability check"""
        
        ability_modifier = (ability_score - 10) // 2
        total_modifier = ability_modifier + proficiency_bonus
        
        roll = self.roll_dice(20, 1, total_modifier, advantage_type)
        
        success = False
        if dc is not None:
            success = roll.total >= dc
        
        return roll, success
    
    def saving_throw(
        self,
        ability_score: int,
        proficiency_bonus: int = 0,
        advantage_type: AdvantageType = AdvantageType.NORMAL,
        dc: int = 10
    ) -> Tuple[DiceRoll, bool]:
        """Perform a saving throw"""
        return self.ability_check(ability_score, proficiency_bonus, advantage_type, dc)
    
    def attack_roll(
        self,
        attack_bonus: int,
        advantage_type: AdvantageType = AdvantageType.NORMAL,
        target_ac: Optional[int] = None
    ) -> Tuple[DiceRoll, bool]:
        """Perform an attack roll"""
        
        roll = self.roll_dice(20, 1, attack_bonus, advantage_type)
        
        hit = False
        if target_ac is not None:
            hit = roll.total >= target_ac or roll.critical
        
        return roll, hit
    
    def damage_roll(
        self,
        damage_dice: str,
        damage_type: DamageType = DamageType.SLASHING,
        critical: bool = False
    ) -> DiceRoll:
        """Roll damage dice"""
        
        count, sides, modifier = self.parse_dice_notation(damage_dice)
        
        # On critical hits, double the dice (not the modifier)
        if critical:
            count *= 2
        
        return self.roll_dice(sides, count, modifier)
    
    def full_attack(
        self,
        attack_bonus: int,
        damage_dice: str,
        target_ac: int,
        damage_type: DamageType = DamageType.SLASHING,
        advantage_type: AdvantageType = AdvantageType.NORMAL
    ) -> AttackResult:
        """Perform a complete attack with damage"""
        
        # Attack roll
        attack_roll, hit = self.attack_roll(attack_bonus, advantage_type, target_ac)
        
        damage_rolls = []
        total_damage = 0
        
        if hit:
            # Damage roll
            damage_roll = self.damage_roll(damage_dice, damage_type, attack_roll.critical)
            damage_rolls.append(damage_roll)
            total_damage = damage_roll.total
        
        return AttackResult(
            attack_roll=attack_roll,
            damage_rolls=damage_rolls,
            hit=hit,
            critical=attack_roll.critical,
            total_damage=total_damage,
            damage_types=[damage_type]
        )
    
    def death_saving_throw(self) -> Tuple[DiceRoll, str]:
        """Perform a death saving throw"""
        roll = self.roll_dice(20, 1)
        
        if roll.results[0] == 1:
            result = "critical_failure"  # 2 failures
        elif roll.results[0] == 20:
            result = "critical_success"  # Regain 1 HP
        elif roll.total >= 10:
            result = "success"
        else:
            result = "failure"
        
        return roll, result
    
    def initiative_roll(self, dexterity_modifier: int) -> DiceRoll:
        """Roll initiative"""
        return self.roll_dice(20, 1, dexterity_modifier)
    
    def get_proficiency_bonus(self, level: int) -> int:
        """Get proficiency bonus for a given level"""
        return self.proficiency_by_level.get(level, 2)
    
    def calculate_ac(
        self,
        base_ac: int,
        dex_modifier: int,
        max_dex_bonus: Optional[int] = None,
        armor_bonus: int = 0,
        shield_bonus: int = 0,
        natural_armor: int = 0
    ) -> int:
        """Calculate Armor Class"""
        
        effective_dex = dex_modifier
        if max_dex_bonus is not None:
            effective_dex = min(dex_modifier, max_dex_bonus)
        
        return base_ac + effective_dex + armor_bonus + shield_bonus + natural_armor
    
    def calculate_hp(self, level: int, constitution_modifier: int, hit_die: int, average: bool = True) -> int:
        """Calculate hit points"""
        
        if level <= 0:
            return 1
        
        # First level gets max hit die + con modifier
        hp = hit_die + constitution_modifier
        
        # Subsequent levels
        for _ in range(level - 1):
            if average:
                # Use average (rounded up)
                hp += (hit_die // 2) + 1 + constitution_modifier
            else:
                # Roll for HP
                roll = self.roll_dice(hit_die, 1)
                hp += roll.total + constitution_modifier
        
        return max(hp, level)  # Minimum 1 HP per level
    
    def spell_save_dc(self, proficiency_bonus: int, spellcasting_modifier: int) -> int:
        """Calculate spell save DC"""
        return 8 + proficiency_bonus + spellcasting_modifier
    
    def spell_attack_bonus(self, proficiency_bonus: int, spellcasting_modifier: int) -> int:
        """Calculate spell attack bonus"""
        return proficiency_bonus + spellcasting_modifier