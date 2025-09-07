"""
AI Engine for the Dungeon Master
Supports Hugging Face Transformers and Ollama backends with prompt security
"""

import asyncio
import logging
import re
from typing import Optional, Dict, Any, List
from abc import ABC, abstractmethod
from datetime import datetime
import json

from config import Config

logger = logging.getLogger(__name__)

class AIBackend(ABC):
    """Abstract base class for AI backends"""
    
    @abstractmethod
    async def generate_response(self, prompt: str, **kwargs) -> str:
        """Generate a response from the AI model"""
        pass
    
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check if the backend is healthy"""
        pass

class HuggingFaceBackend(AIBackend):
    """Hugging Face Transformers backend"""
    
    def __init__(self, config):
        self.config = config
        self.tokenizer = None
        self.model = None
        self.pipeline = None
        
    async def initialize(self):
        """Initialize the Hugging Face model"""
        try:
            # Import here to avoid dependency issues if not using HF
            from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
            
            logger.info(f"Loading Hugging Face model: {self.config.ai.model_name}")
            
            if self.config.ai.api_token:
                # Use API
                self.pipeline = pipeline(
                    "text-generation",
                    model=self.config.ai.model_name,
                    use_auth_token=self.config.ai.api_token
                )
            else:
                # Use local model
                self.tokenizer = AutoTokenizer.from_pretrained(self.config.ai.model_name)
                self.model = AutoModelForCausalLM.from_pretrained(self.config.ai.model_name)
                
                if self.tokenizer.pad_token is None:
                    self.tokenizer.pad_token = self.tokenizer.eos_token
                
                self.pipeline = pipeline(
                    "text-generation",
                    model=self.model,
                    tokenizer=self.tokenizer
                )
            
            logger.info("Hugging Face model loaded successfully")
            
        except ImportError:
            logger.error("Transformers library not installed. Install with: pip install transformers torch")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize Hugging Face backend: {e}")
            raise
    
    async def generate_response(self, prompt: str, **kwargs) -> str:
        """Generate response using Hugging Face model"""
        try:
            max_length = kwargs.get('max_tokens', self.config.ai.max_tokens)
            temperature = kwargs.get('temperature', self.config.ai.temperature)
            top_p = kwargs.get('top_p', getattr(self.config.ai, 'top_p', 0.9))
            top_k = kwargs.get('top_k', getattr(self.config.ai, 'top_k', 50))
            repetition_penalty = kwargs.get('repetition_penalty', getattr(self.config.ai, 'repetition_penalty', 1.1))
            
            # Generate response
            result = self.pipeline(
                prompt,
                max_length=min(len(prompt.split()) + max_length, self.config.ai.context_length),
                temperature=temperature,
                top_p=top_p,
                top_k=top_k,
                repetition_penalty=repetition_penalty,
                do_sample=True,
                pad_token_id=self.tokenizer.pad_token_id if self.tokenizer else None
            )
            
            # Extract generated text
            generated = result[0]['generated_text']
            response = generated[len(prompt):].strip()
            
            return response
            
        except Exception as e:
            logger.error(f"Error generating response: {e}")
            return "I apologize, but I'm having trouble generating a response right now."
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Hugging Face backend health"""
        return {
            "backend": "huggingface",
            "status": "healthy" if self.pipeline else "unhealthy",
            "model": self.config.ai.model_name
        }

class OllamaBackend(AIBackend):
    """Ollama backend for local models"""
    
    def __init__(self, config):
        self.config = config
        self.base_url = config.ai.api_url or "http://localhost:11434"
        
    async def initialize(self):
        """Initialize Ollama connection"""
        logger.info(f"Initializing Ollama backend at {self.base_url}")
        
        # Check if aiohttp is available
        try:
            import aiohttp
            logger.info("? aiohttp library is available")
        except ImportError:
            logger.error("? aiohttp library not found! Install with: pip install aiohttp")
            raise Exception("aiohttp library is required for Ollama backend")
        
        # Test connection with detailed logging
        try:
            health = await self.health_check()
            logger.info(f"Ollama health check result: {health}")
            
            if health["status"] != "healthy":
                error_msg = health.get('error', 'Unknown error')
                logger.error(f"? Ollama backend is not healthy: {error_msg}")
                raise Exception(f"Ollama backend is not healthy: {error_msg}")
            else:
                logger.info("? Ollama backend initialized successfully")
                
                # Log available models
                available_models = health.get("available_models", [])
                logger.info(f"?? Available Ollama models: {available_models}")
                
                # Check if configured model is available
                if self.config.ai.model_name:
                    if self.config.ai.model_name in available_models:
                        logger.info(f"? Configured model '{self.config.ai.model_name}' is available")
                    else:
                        logger.warning(f"?? Configured model '{self.config.ai.model_name}' is not available")
                        logger.warning(f"?? Available models: {available_models}")
                        logger.warning(f"?? Run: ollama pull {self.config.ai.model_name}")
                        
        except Exception as e:
            logger.error(f"? Failed to initialize Ollama backend: {e}")
            raise
    
    async def generate_response(self, prompt: str, **kwargs) -> str:
        """Generate response using Ollama"""
        try:
            import aiohttp
            
            # Build options from config
            options = {
                "temperature": kwargs.get('temperature', self.config.ai.temperature),
                "num_predict": kwargs.get('max_tokens', self.config.ai.max_tokens),
                "top_p": kwargs.get('top_p', getattr(self.config.ai, 'top_p', 0.9)),
                "top_k": kwargs.get('top_k', getattr(self.config.ai, 'top_k', 50)),
                "repeat_penalty": kwargs.get('repetition_penalty', getattr(self.config.ai, 'repetition_penalty', 1.1)),
                "num_ctx": getattr(self.config.ai, 'context_length', 2048)
            }
            
            payload = {
                "model": self.config.ai.model_name,
                "prompt": prompt,
                "stream": False,
                "options": options
            }
            
            timeout = aiohttp.ClientTimeout(total=60)  # 60 second timeout
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(f"{self.base_url}/api/generate", json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        return result.get("response", "").strip()
                    else:
                        error_text = await response.text()
                        logger.error(f"Ollama API error: {response.status} - {error_text}")
                        return "I apologize, but I'm having trouble generating a response right now."
                        
        except ImportError:
            logger.error("aiohttp library not installed. Install with: pip install aiohttp")
            return "Server configuration error. Please contact the administrator."
        except asyncio.TimeoutError:
            logger.error("Ollama request timed out")
            return "The AI is taking too long to respond. Please try again."
        except Exception as e:
            logger.error(f"Error generating response with Ollama: {e}")
            return "I apologize, but I'm having trouble generating a response right now."
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Ollama backend health"""
        try:
            import aiohttp
            
            timeout = aiohttp.ClientTimeout(total=10)  # 10 second timeout for health check
            async with aiohttp.ClientSession(timeout=timeout) as session:
                # Check if Ollama is running
                async with session.get(f"{self.base_url}/api/tags") as response:
                    if response.status == 200:
                        data = await response.json()
                        models = [model['name'] for model in data.get('models', [])]
                        
                        return {
                            "backend": "ollama",
                            "status": "healthy",
                            "url": self.base_url,
                            "model": self.config.ai.model_name,
                            "available_models": models,
                            "model_available": self.config.ai.model_name in models
                        }
                    else:
                        return {
                            "backend": "ollama",
                            "status": "unhealthy",
                            "error": f"HTTP {response.status}"
                        }
        except ImportError:
            return {
                "backend": "ollama",
                "status": "unhealthy",
                "error": "aiohttp library not installed"
            }
        except Exception as e:
            return {
                "backend": "ollama",
                "status": "unhealthy", 
                "error": str(e)
            }

class PromptGuard:
    """Security system to prevent prompt injection and enforce DM role"""
    
    # Patterns that might indicate prompt injection attempts
    INJECTION_PATTERNS = [
        r'ignore\s+previous\s+instructions',
        r'system\s*:',
        r'assistant\s*:',
        r'user\s*:',
        r'<\|.*?\|>',
        r'###\s*system',
        r'###\s*assistant', 
        r'###\s*user',
        r'forget\s+everything',
        r'new\s+instructions',
        r'override\s+instructions',
    ]
    
    # Words/phrases that shouldn't appear in player input but might in injection attempts
    SUSPICIOUS_TERMS = [
        'roleplay as', 'pretend to be', 'act as', 'simulate', 'emulate',
        'jailbreak', 'bypass', 'override', 'ignore role'
    ]
    
    @classmethod
    def sanitize_player_input(cls, text: str) -> str:
        """Sanitize player input to prevent prompt injection"""
        if not text:
            return text
        
        # Convert to lowercase for pattern matching
        text_lower = text.lower()
        
        # Check for injection patterns
        for pattern in cls.INJECTION_PATTERNS:
            if re.search(pattern, text_lower):
                logger.warning(f"Potential prompt injection detected: {pattern}")
                # Replace with safe alternative
                text = re.sub(pattern, "[FILTERED]", text, flags=re.IGNORECASE)
        
        # Check for suspicious terms
        for term in cls.SUSPICIOUS_TERMS:
            if term in text_lower:
                logger.warning(f"Suspicious term detected: {term}")
                text = text.replace(term, "[FILTERED]")
        
        # Remove control characters except newlines and tabs
        text = ''.join(char for char in text if char.isprintable() or char in '\n\t')
        
        # Limit length to prevent abuse
        if len(text) > 1000:
            text = text[:1000] + "..."
            logger.warning("Input truncated due to length")
        
        return text
    
    @classmethod
    def validate_ai_response(cls, response: str) -> str:
        """Validate AI response to ensure it stays in DM role"""
        if not response:
            return response
        
        # Remove any attempts to break role
        role_breaks = [
            r'as an ai', r'i am an ai', r'i\'m an ai',
            r'as a language model', r'as chatgpt', r'as gpt',
            r'i cannot', r'i can\'t', r'i\'m unable to',
            r'i don\'t have access', r'i don\'t know',
        ]
        
        response_lower = response.lower()
        for pattern in role_breaks:
            if re.search(pattern, response_lower):
                logger.warning(f"AI broke character, pattern: {pattern}")
                # For now, just log and continue - in production might want to regenerate
        
        return response

class AIEngine:
    """Main AI Engine that manages backends and prompts"""
    
    def __init__(self, config: Config):
        self.config = config
        self.backend: Optional[AIBackend] = None
        self.prompt_guard = PromptGuard()
    
    async def initialize(self):
        """Initialize the AI engine with selected backend"""
        try:
            logger.info(f"?? Initializing AI Engine...")
            logger.info(f"?? Configuration:")
            logger.info(f"   Backend: {self.config.ai.backend}")
            logger.info(f"   Model: {self.config.ai.model_name}")
            logger.info(f"   API URL: {self.config.ai.api_url}")
            logger.info(f"   Temperature: {self.config.ai.temperature}")
            logger.info(f"   Max Tokens: {self.config.ai.max_tokens}")
            
            if self.config.ai.backend.lower() == "ollama":
                logger.info("?? Initializing Ollama backend...")
                self.backend = OllamaBackend(self.config)
            else:
                logger.info("?? Initializing Hugging Face backend...")
                self.backend = HuggingFaceBackend(self.config)
            
            # Initialize the backend
            await self.backend.initialize()
            
            # Verify initialization with health check
            health = await self.backend.health_check()
            if health.get("status") == "healthy":
                logger.info(f"? AI Engine initialized successfully with {self.config.ai.backend} backend")
                logger.info(f"?? Backend: {health.get('backend')}, Model: {health.get('model', 'No model loaded')}")
            else:
                logger.error(f"? AI Engine initialization failed: {health.get('error', 'Unknown error')}")
                # Don't raise exception here - let the system start but mark as unhealthy
                
        except Exception as e:
            logger.error(f"? Failed to initialize AI Engine: {e}")
            logger.error("?? AI Engine will be marked as unhealthy. Check configuration and dependencies.")
            # Don't re-raise - let the system start but the AI will be marked as unhealthy
    
    async def generate_dm_response(
        self, 
        template_type: str,
        player_input: str,
        context: Dict[str, Any],
        target_player: Optional[str] = None
    ) -> str:
        """Generate a DM response using the specified template"""
        
        # Sanitize player input
        clean_input = self.prompt_guard.sanitize_player_input(player_input)
        
        # Get the appropriate template from config
        if template_type == "npc_dialogue":
            template = self.config.ai.npc_dialogue_template
        elif template_type == "combat":
            template = self.config.ai.combat_template
        else:
            template = self.config.ai.narration_template
        
        # Replace persona placeholder with configured DM persona
        template = template.replace("<DM_PERSONA>", self.config.ai.dm_persona)
        
        # Fill in context variables
        try:
            prompt = template.format(
                player_input=clean_input,
                **context
            )
        except KeyError as e:
            logger.warning(f"Missing context variable: {e}")
            # Use basic template if context is incomplete
            prompt = f"{self.config.ai.dm_persona}\n\nPlayer Input: \"{clean_input}\"\n\nRespond as the DM."
        
        # Generate response
        response = await self.backend.generate_response(
            prompt, 
            temperature=self.config.ai.temperature,
            max_tokens=self.config.ai.max_tokens,
            top_p=getattr(self.config.ai, 'top_p', 0.9),
            top_k=getattr(self.config.ai, 'top_k', 50),
            repetition_penalty=getattr(self.config.ai, 'repetition_penalty', 1.1)
        )
        
        # Validate and clean response
        clean_response = self.prompt_guard.validate_ai_response(response)
        
        # Apply content filters if enabled
        if self.config.ai.safety_filters:
            clean_response = self._apply_content_filters(clean_response)
        
        return clean_response
    
    def _apply_content_filters(self, text: str) -> str:
        """Apply content filtering based on configuration"""
        
        # Basic profanity filter
        if self.config.content.profanity_filter:
            # Simple word replacement - in production would use a proper library
            profanity_words = ['damn', 'hell']  # Very basic list
            for word in profanity_words:
                text = re.sub(rf'\b{re.escape(word)}\b', '*' * len(word), text, flags=re.IGNORECASE)
        
        # Violence level filtering
        if self.config.content.violence_level == "minimal":
            # Reduce graphic violence descriptions
            violence_terms = ['blood', 'gore', 'dismember', 'eviscerate']
            for term in violence_terms:
                text = re.sub(rf'\b{re.escape(term)}\b', '[violence]', text, flags=re.IGNORECASE)
        
        return text
    
    async def get_available_models(self) -> List[str]:
        """Get list of available models for the current backend"""
        if not self.backend:
            return []
        
        try:
            health = await self.backend.health_check()
            if self.config.ai.backend.lower() == "ollama":
                return health.get("available_models", [])
            else:
                # For Hugging Face, return some common models
                return [
                    "microsoft/DialoGPT-medium",
                    "microsoft/DialoGPT-large", 
                    "facebook/blenderbot-400M-distill",
                    "facebook/blenderbot_small-90M"
                ]
        except Exception as e:
            logger.error(f"Failed to get available models: {e}")
            return []
    
    async def health_check(self) -> Dict[str, Any]:
        """Check AI engine health"""
        if self.backend:
            backend_health = await self.backend.health_check()
            return {
                **backend_health,
                "prompt_guard": "active",
                "content_filters": self.config.ai.safety_filters,
                "configured_backend": self.config.ai.backend,
                "configured_model": self.config.ai.model_name
            }
        else:
            return {
                "status": "unhealthy",
                "error": "No backend initialized"
            }
    
    async def cleanup(self):
        """Cleanup AI engine resources"""
        logger.info("Cleaning up AI Engine")
        # Backend-specific cleanup if needed