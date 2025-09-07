# AI-Powered Dungeon Master

A complete multiplayer Python application that functions as an AI-powered Dungeon Master for Dungeons & Dragons. Features dynamic storytelling, real-time multiplayer support, persistent worldbuilding, and AI-driven narration.

## Features

### 🤖 AI Integration
- **Multiple Backends**: Support for Hugging Face Transformers and Ollama
- **Switchable Configuration**: Easy backend switching via config file
- **Prompt Security**: Built-in protection against prompt injection attacks
- **DM Persona**: AI maintains strict Dungeon Master role and character

### 🎮 Game State Management
- **Persistent World**: Characters, NPCs, locations, quests stored in JSON/SQLite
- **Character System**: Full D&D 5e character creation and management
- **Dynamic World**: AI-driven world events and NPC interactions
- **Knowledge Tracking**: Separate player knowledge vs. global state (fog-of-war)

### 👥 Multiplayer Features
- **Real-time Communication**: WebSocket-based multiplayer with up to 6 players
- **Turn Management**: Initiative tracking for combat and exploration
- **Scene Management**: Multiple concurrent scenes for split-party adventures
- **Private Channels**: Whispers, secret rolls, and DM-only information
- **Voting System**: Group decision making with configurable rules

### 🎲 D&D 5e Rules Engine
- **Complete Dice System**: All standard dice with advantage/disadvantage
- **Combat Mechanics**: Initiative, attacks, damage, conditions, death saves
- **Skill System**: Ability checks, saving throws, proficiency bonuses
- **Character Progression**: Experience points, leveling, ability improvements

### 🔒 Security & Safety
- **Authentication**: Token-based auth with session management
- **Rate Limiting**: Prevents spam and abuse
- **Content Filtering**: Configurable profanity and harassment detection
- **Audit Logging**: Complete action history and session transcripts

## Quick Start

### Prerequisites
- Python 3.8 or higher
- 4GB+ RAM (for local AI models)
- 2GB+ disk space

### Installation

1. **Clone the repository**
git clone <repository-url> cd ai-dungeon-master

2. **Create virtual environment**
python -m venv venv source venv/bin/activate  # On Windows: venv\Scripts\activate

3. **Install dependencies**
pip install -r requirements.txt

### Configuration

1. **Create configuration file**
cp config.example.json config.json

2. **Configure AI Backend**
   
   **For Hugging Face:**
{ "ai": { "backend": "huggingface", "model_name": "microsoft/DialoGPT-medium", "api_token": "your_huggingface_token_here" } }

   **For Ollama:**
{ "ai": { "backend": "ollama", "model_name": "llama2:7b", "api_url": "http://localhost:11434" } }

3. **Environment Variables (Optional)**
export AI_BACKEND=huggingface export AI_MODEL_NAME=microsoft/DialoGPT-medium export AI_API_TOKEN=your_token_here export STORAGE_PATH=./data export DEBUG=true

### Running the Server

1. **Start the application**
python main.py

The server will start on http://localhost:8000

2. **Access the API**
- Health check: `GET /health`
- API documentation: `GET /docs`
- WebSocket endpoint: `ws://localhost:8000/ws/{campaign_id}/{player_id}?token={auth_token}`

## API Usage

### Authentication

1. **Register a new user**
curl -X POST "http://localhost:8000/api/v1/auth/register" 
-H "Content-Type: application/json" 
-d '{"username": "player1", "email": "player1@example.com"}'

2. **Login**
curl -X POST "http://localhost:8000/api/v1/auth/login" 
-H "Content-Type: application/json" 
-d '{"username": "player1"}'

### Campaign Management

1. **Create a campaign**
curl -X POST "http://localhost:8000/api/v1/campaigns" 
-H "Authorization: Bearer YOUR_TOKEN" 
-H "Content-Type: application/json" 
-d '{"name": "Lost Mine of Phandelver", "description": "A classic D&D adventure"}'

2. **Join a campaign**
curl -X POST "http://localhost:8000/api/v1/campaigns/{campaign_id}/join" 
-H "Authorization: Bearer YOUR_TOKEN"

### Character Creation
curl -X POST "http://localhost:8000/api/v1/campaigns/{campaign_id}/characters" 
-H "Authorization: Bearer YOUR_TOKEN" 
-H "Content-Type: application/json" 
-d '{ "name": "Thorin Ironforge", "race": "DWARF", "character_class": "FIGHTER", "background": "Soldier", "personality": "Brave and loyal" }'

### WebSocket Communication

Connect to the WebSocket endpoint for real-time gameplay:
const ws = new WebSocket(ws://localhost:8000/ws/${campaignId}/${playerId}?token=${authToken});
// Send a chat message ws.send(JSON.stringify({ type: "chat", message: "I want to search for traps" }));
// Send a game action ws.send(JSON.stringify({ type: "game_action", description: "I attack the goblin with my sword" }));
// Roll dice ws.send(JSON.stringify({ type: "dice_roll", dice: "d20", modifier: 5, reason: "Attack roll" }));

## Demo Campaign

The application includes a sample campaign with:

### Characters
- **Thorin Ironforge** (Dwarf Fighter) - Tank/Melee
- **Lyra Moonwhisper** (Elf Wizard) - Spellcaster
- **Pip Lightfinger** (Halfling Rogue) - Stealth/Skills

### Locations
- **The Prancing Pony** - Starting tavern
- **Whispering Woods** - Dangerous forest area
- **Goblin Caves** - First dungeon

### Sample Quest
**"Missing Merchant"** - Find and rescue a merchant lost in the Whispering Woods

### Demo Script

1. **Start the server**
python main.py

2. **Create three players** (run in separate terminals)
Terminal 1
python demo/create_demo_session.py --player thorin
Terminal 2
python demo/create_demo_session.py --player lyra
Terminal 3
python demo/create_demo_session.py --player pip

3. **Run split-party demo**
python demo/split_party_demo.py

This demonstrates:
- Multiple players in different scenes
- Private whispers between players
- Secret skill checks
- AI DM responses to player actions

## Configuration Options

### AI Settings
- `backend`: "huggingface" or "ollama"
- `model_name`: Model to use for AI responses
- `temperature`: Response randomness (0.0-2.0)
- `max_tokens`: Maximum response length
- `safety_filters`: Enable content filtering

### Game Settings
- `ruleset`: D&D edition ("5e")
- `initiative_style`: "standard", "group", or "theater"
- `voting_rules`: "majority", "unanimous", or "gm_override"
- `turn_timer_seconds`: Optional turn time limits

### Multiplayer Settings
- `max_players_per_campaign`: Player limit (default: 6)
- `max_concurrent_scenes`: Scene limit (default: 3)  
- `message_rate_limit`: Messages per minute per player
- `session_timeout_minutes`: Auto-disconnect time

### Content Settings
- `content_rating`: "PG", "PG-13", or "R"
- `violence_level`: "minimal", "moderate", or "high"
- `profanity_filter`: Enable profanity filtering
- `harassment_detection`: Enable harassment detection

## Testing

Run the test suite:
Install test dependencies
pip install pytest pytest-asyncio
Run all tests
pytest
Run specific test categories
pytest tests/test_rules.py          # Rules engine tests pytest tests/test_multiplayer.py    # Multiplayer tests
pytest tests/test_ai_engine.py      # AI engine tests pytest tests/test_game_state.py     # Game state tests
Run load tests
pytest tests/test_load.py -s        # Test with 6 concurrent players

## Architecture

### Core Modules

- **main.py** - FastAPI application entry point
- **config.py** - Configuration management
- **ai_engine.py** - AI model backends and prompt management  
- **game_state.py** - Campaign, character, and world state
- **multiplayer.py** - Real-time communication and turn management
- **rules.py** - D&D 5e mechanics and dice rolling
- **storage.py** - Persistent data storage (JSON/SQLite)
- **interface.py** - REST API endpoints
- **auth.py** - Authentication and security
- **logging_audit.py** - Action logging and session transcripts

### Data Flow

1. **Player connects** via WebSocket with auth token
2. **Action submitted** through WebSocket or REST API  
3. **Rules engine** processes dice rolls and mechanics
4. **AI engine** generates DM response based on context
5. **Game state** updated and persisted to storage
6. **Response broadcast** to appropriate players via WebSocket
7. **Audit log** records all actions for history/rollback

## Deployment

### Production Deployment

1. **Use environment variables** instead of config files
2. **Set up reverse proxy** (nginx) for WebSocket support  
3. **Configure SSL/TLS** for secure connections
4. **Set up monitoring** (logging, health checks)
5. **Use production database** (PostgreSQL recommended)
6. **Configure content delivery** for static assets

### Docker Deployment
FROM python:3.9-slim
WORKDIR /app COPY requirements.txt . RUN pip install -r requirements.txt
COPY . .
EXPOSE 8000 CMD ["python", "main.py"]
docker build -t ai-dungeon-master . docker run -p 8000:8000 -e AI_BACKEND=ollama ai-dungeon-master

### Scaling Considerations

- **Database**: Use PostgreSQL with connection pooling
- **AI Backend**: Consider API-based models for scale  
- **WebSockets**: Use Redis for session storage across instances
- **Load Balancing**: Sticky sessions required for WebSocket connections

## Troubleshooting

### Common Issues

1. **AI Model Loading Fails**
   - Check model name and API tokens
   - Verify sufficient RAM for local models
   - Try smaller models if memory limited

2. **WebSocket Connection Issues**
   - Verify auth token is valid
   - Check firewall settings
   - Ensure WebSocket proxy configuration

3. **Performance Issues**
   - Monitor CPU/RAM usage during AI inference
   - Consider reducing max_tokens for faster responses
   - Enable request rate limiting

4. **Storage Issues**
   - Check disk space and permissions
   - Verify SQLite database isn't corrupted
   - Consider switching to PostgreSQL for production

### Debug Mode

Enable debug logging:
export DEBUG=true python main.py

This provides detailed logs for:
- AI model inference
- WebSocket connections  
- Database operations
- Rule engine calculations

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality  
4. Ensure all tests pass
5. Submit a pull request

### Development Setup
Install development dependencies
pip install -r requirements-dev.txt
Run linting
flake8 .
Run type checking
mypy .
Format code
black .

## License

This project is licensed under the MIT License. See LICENSE file for details.

## Acknowledgments

- D&D 5e System Reference Document
- Hugging Face Transformers library
- FastAPI and Starlette frameworks  
- The open source D&D community

## Support

For questions, issues, or feature requests:
- Open an issue on GitHub
- Check the documentation at `/docs`
- Join our Discord community