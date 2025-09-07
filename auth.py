"""
Authentication and Authorization System
Handles user sessions, rate limiting, and security
"""

import asyncio
import logging
import secrets
import time
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
import hashlib
import hmac
from collections import defaultdict, deque

logger = logging.getLogger(__name__)

class RateLimiter:
    """Rate limiting for API requests and WebSocket messages"""
    
    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.request_times: Dict[str, deque] = defaultdict(deque)
        self._lock = asyncio.Lock()
    
    async def check_rate_limit(self, identifier: str) -> bool:
        """Check if identifier is within rate limits"""
        async with self._lock:
            now = time.time()
            window_start = now - self.window_seconds
            
            # Clean old requests
            while (self.request_times[identifier] and 
                   self.request_times[identifier][0] < window_start):
                self.request_times[identifier].popleft()
            
            # Check if under limit
            if len(self.request_times[identifier]) >= self.max_requests:
                return False
            
            # Add current request
            self.request_times[identifier].append(now)
            return True
    
    def get_remaining_requests(self, identifier: str) -> int:
        """Get remaining requests for identifier"""
        current_count = len(self.request_times.get(identifier, []))
        return max(0, self.max_requests - current_count)

class ContentFilter:
    """Content filtering and moderation"""
    
    def __init__(self):
        # Basic profanity list - in production would use a comprehensive library
        self.profanity_words = {
            'mild': ['damn', 'hell', 'crap'],
            'moderate': ['shit', 'bitch', 'bastard'],
            'severe': []  # Would contain stronger words
        }
        
        # Harassment patterns
        self.harassment_patterns = [
            r'\b(kill\s+yourself|kys)\b',
            r'\b(go\s+die)\b',
            r'\b(you\s+suck)\b'
        ]
    
    def filter_content(self, text: str, severity: str = "moderate") -> str:
        """Filter content based on severity level"""
        if not text:
            return text
        
        filtered_text = text.lower()
        
        # Apply profanity filter
        for level in ['mild', 'moderate', 'severe']:
            for word in self.profanity_words[level]:
                if word in filtered_text:
                    replacement = '*' * len(word)
                    filtered_text = filtered_text.replace(word, replacement)
            
            # Stop at requested severity
            if level == severity:
                break
        
        return filtered_text
    
    def check_harassment(self, text: str) -> bool:
        """Check if text contains harassment"""
        import re
        text_lower = text.lower()
        
        for pattern in self.harassment_patterns:
            if re.search(pattern, text_lower):
                return True
        
        return False

class AuthManager:
    """Authentication and session management"""
    
    def __init__(self):
        self.secret_key = secrets.token_hex(32)  # In production, load from environment
        self.active_tokens: Dict[str, Dict[str, Any]] = {}
        self.rate_limiter = RateLimiter()
        self.content_filter = ContentFilter()
        self._lock = asyncio.Lock()
    
    async def create_token(self, player_id: str, username: str) -> str:
        """Create a new authentication token"""
        async with self._lock:
            # Generate token
            token_data = f"{player_id}:{username}:{int(time.time())}"
            token = secrets.token_urlsafe(32)
            
            # Create signature
            signature = hmac.new(
                self.secret_key.encode(),
                token_data.encode(),
                hashlib.sha256
            ).hexdigest()
            
            # Store token info
            self.active_tokens[token] = {
                "player_id": player_id,
                "username": username,
                "created_at": datetime.utcnow(),
                "last_used": datetime.utcnow(),
                "signature": signature,
                "token_data": token_data
            }
            
            logger.info(f"Created token for player {player_id}")
            return token
    
    async def validate_token(self, token: str) -> Dict[str, Any]:
        """Validate an authentication token"""
        async with self._lock:
            if token not in self.active_tokens:
                raise ValueError("Invalid token")
            
            token_info = self.active_tokens[token]
            
            # Check if token is expired (24 hours)
            if datetime.utcnow() - token_info["created_at"] > timedelta(hours=24):
                del self.active_tokens[token]
                raise ValueError("Token expired")
            
            # Verify signature
            expected_signature = hmac.new(
                self.secret_key.encode(),
                token_info["token_data"].encode(),
                hashlib.sha256
            ).hexdigest()
            
            if not hmac.compare_digest(token_info["signature"], expected_signature):
                del self.active_tokens[token]
                raise ValueError("Token signature invalid")
            
            # Update last used
            token_info["last_used"] = datetime.utcnow()
            
            return {
                "player_id": token_info["player_id"],
                "username": token_info["username"]
            }
    
    async def revoke_token(self, token: str) -> bool:
        """Revoke an authentication token"""
        async with self._lock:
            if token in self.active_tokens:
                del self.active_tokens[token]
                return True
            return False
    
    async def cleanup_expired_tokens(self):
        """Clean up expired tokens"""
        async with self._lock:
            now = datetime.utcnow()
            expired_tokens = []
            
            for token, info in self.active_tokens.items():
                if now - info["created_at"] > timedelta(hours=24):
                    expired_tokens.append(token)
            
            for token in expired_tokens:
                del self.active_tokens[token]
            
            if expired_tokens:
                logger.info(f"Cleaned up {len(expired_tokens)} expired tokens")
    
    async def get_active_sessions(self) -> int:
        """Get count of active sessions"""
        await self.cleanup_expired_tokens()
        return len(self.active_tokens)