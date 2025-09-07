#!/usr/bin/env python3
"""
Enhanced AI-Powered Dungeon Master
A complete multiplayer D&D experience with AI narration and dynamic worldbuilding.
"""

import asyncio
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from contextlib import asynccontextmanager
import logging
from typing import Dict, List, Optional
import json
from datetime import datetime

from ai_engine import AIEngine
from game_state import GameStateManager, Campaign, Party, Scene, Player
from multiplayer import MultiplayerManager, ConnectionManager
from interface import GameAPI
from storage import StorageManager
from auth import AuthManager
from logging_audit import AuditLogger
from rules import RulesEngine
from config import Config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global managers
config = Config()
storage_manager = StorageManager(config.storage_path)
auth_manager = AuthManager()
ai_engine = AIEngine(config)
rules_engine = RulesEngine()
game_state_manager = GameStateManager(storage_manager)
connection_manager = ConnectionManager()
multiplayer_manager = MultiplayerManager(connection_manager, game_state_manager)
audit_logger = AuditLogger(storage_manager)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    logger.info("Starting AI-Powered Dungeon Master")
    
    # Initialize systems
    await storage_manager.initialize()
    await ai_engine.initialize()
    await game_state_manager.initialize()
    
    # Set rules engine for multiplayer manager
    multiplayer_manager.set_rules_engine(rules_engine)
    
    # Set AI engine for multiplayer manager  
    multiplayer_manager.set_ai_engine(ai_engine)

    yield
    
    # Cleanup
    await storage_manager.close()
    await ai_engine.cleanup()
    logger.info("Shutdown complete")

# Create FastAPI app
app = FastAPI(
    title="AI-Powered Dungeon Master",
    description="Multiplayer D&D experience with AI narration",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Security
security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Validate user token and return player info"""
    try:
        player_info = await auth_manager.validate_token(credentials.credentials)
        return player_info
    except Exception as e:
        logger.warning(f"Authentication failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

# Create GameAPI with proper dependency injection
game_api = GameAPI(
    game_state_manager=game_state_manager,
    multiplayer_manager=multiplayer_manager,
    ai_engine=ai_engine,
    rules_engine=rules_engine,
    auth_manager=auth_manager,
    audit_logger=audit_logger,
    config=config
)

# Override the get_current_user method in GameAPI
game_api.get_current_user = get_current_user

# Include API routes
app.include_router(game_api.router, prefix="/api/v1")

@app.websocket("/ws/{campaign_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, campaign_id: str, player_id: str):
    """WebSocket endpoint for real-time multiplayer communication"""
    try:
        # Validate connection
        token = websocket.query_params.get("token")
        if not token:
            await websocket.close(code=4001, reason="No token provided")
            return
            
        player_info = await auth_manager.validate_token(token)
        if player_info["player_id"] != player_id:
            await websocket.close(code=4001, reason="Invalid token")
            return
        
        await websocket.accept()
        await connection_manager.connect(websocket, campaign_id, player_id)
        
        logger.info(f"Player {player_id} connected to campaign {campaign_id}")
        
        # Send initial game state
        campaign = await game_state_manager.get_campaign(campaign_id)
        if campaign:
            await connection_manager.send_to_player(
                campaign_id, player_id, {
                    "type": "game_state",
                    "data": await campaign.get_player_view(player_id)
                }
            )
        
        # Handle incoming messages
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            await multiplayer_manager.handle_player_action(
                campaign_id=campaign_id,
                player_id=player_id,
                action=message
            )
            
    except WebSocketDisconnect:
        logger.info(f"Player {player_id} disconnected from campaign {campaign_id}")
        await connection_manager.disconnect(campaign_id, player_id)
        
        # Notify other players
        await connection_manager.broadcast_to_campaign(
            campaign_id, {
                "type": "player_disconnect",
                "player_id": player_id,
                "timestamp": datetime.utcnow().isoformat()
            }, exclude_player=player_id
        )
    
    except Exception as e:
        logger.error(f"WebSocket error for player {player_id}: {e}")
        await websocket.close(code=1011, reason="Internal error")

@app.get("/")
async def root():
    """Redirect to dashboard"""
    return RedirectResponse(url="/dashboard")

@app.get("/dashboard")
async def dashboard_page():
    """Serve the dashboard page"""
    return FileResponse('static/dashboard.html')

@app.get("/game")
async def game_page():
    """Serve the main game interface"""
    return FileResponse('static/game.html')

@app.get("/settings")
async def settings_page():
    """Serve the settings configuration page"""
    return FileResponse('static/settings.html')

@app.get("/health")
async def health_check():
    """Detailed health check"""
    try:
        # Get AI engine health with detailed info
        ai_health = await ai_engine.health_check()
        
        # Add more diagnostic info
        ai_health["initialization_logs"] = "Check server logs for details"
        
        # Test basic AI functionality if healthy
        if ai_health.get("status") == "healthy":
            try:
                # Try a simple generation test
                test_prompt = "Say hello in one word."
                if ai_engine.backend:
                    test_response = await ai_engine.backend.generate_response(test_prompt, max_tokens=10)
                    ai_health["test_response"] = test_response[:100] if test_response else "No response"
                    ai_health["test_success"] = bool(test_response)
                else:
                    ai_health["test_response"] = "No backend available"
                    ai_health["test_success"] = False
            except Exception as e:
                ai_health["test_error"] = str(e)
                ai_health["test_success"] = False
                
        return {
            "api": "healthy",
            "ai_engine": ai_health,
            "storage": await storage_manager.health_check(),
            "active_connections": len(connection_manager.active_connections),
            "timestamp": datetime.utcnow().isoformat(),
            "debug_info": {
                "config_backend": config.ai.backend,
                "config_model": config.ai.model_name,
                "config_api_url": config.ai.api_url,
                "backend_initialized": ai_engine.backend is not None
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "api": "unhealthy",
            "error": str(e),
            "ai_engine": {"status": "error", "error": str(e)},
            "timestamp": datetime.utcnow().isoformat()
        }

# Enhanced demo login endpoint with better error handling
@app.post("/demo/login")
async def demo_login(username: str = "demo_user"):
    """Demo login endpoint for easy testing"""
    try:
        logger.info(f"Demo login attempt for username: {username}")
        
        # Create or get demo player
        try:
            player_id = await game_state_manager.create_player(username, f"{username}@demo.com")
            logger.info(f"Created new demo player: {player_id}")
        except Exception as e:
            # Player might already exist, try to find them
            logger.info(f"Player creation failed (likely exists): {e}")
            player_id = None
            for player in game_state_manager.players.values():
                if player.username == username:
                    player_id = player.player_id
                    logger.info(f"Found existing demo player: {player_id}")
                    break
            
            if not player_id:
                logger.error(f"Could not create or find player: {username}")
                raise HTTPException(status_code=500, detail="Failed to create or find player")
        
        # Create authentication token
        token = await auth_manager.create_token(player_id, username)
        logger.info(f"Created token for player {player_id}")
        
        return {
            "player_id": player_id,
            "username": username,
            "token": token,
            "message": "Demo login successful",
            "next_steps": {
                "visit_settings": "/settings",
                "visit_game": "/game",
                "api_base": "/api/v1"
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Demo login failed: {e}")
        raise HTTPException(status_code=500, detail=f"Demo login failed: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(
        "ednd:app",
        host=config.host,
        port=config.port,
        reload=config.debug,
        log_level="info"
    )