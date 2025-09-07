/* ==========================================================================
   AI D&D Game Interface - JavaScript - ENHANCED WITH SCENE MANAGEMENT
   ========================================================================== */

// Global variables
let currentCampaign = null;
let currentCharacter = null;
let currentPlayer = null;
let currentScene = null; // ADD THIS - Store current scene info
let websocket = null;
let authToken = localStorage.getItem('authToken') || 'demo-token';
const API_BASE = 'http://localhost:8000/api/v1';
const WS_BASE = 'ws://localhost:8000/ws';

/* ==========================================================================
   Character Stats Management
   ========================================================================== */

// Point buy costs for ability scores
const POINT_BUY_COSTS = {
    8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9
};

const STANDARD_ARRAY = [15, 14, 13, 12, 10, 8];

// Current stat generation method
let currentStatMethod = 'pointbuy';

// Calculate ability modifier
function getAbilityModifier(score) {
    return Math.floor((score - 10) / 2);
}

// Update stat modifiers display (Updated for sliders)
function updateStatModifiers() {
    const stats = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
    
    stats.forEach(stat => {
        const slider = document.getElementById(stat);
        const valueDisplay = document.getElementById(stat + 'Value');
        const modDisplay = document.getElementById(stat + 'Mod');
        
        if (slider && valueDisplay && modDisplay) {
            const score = parseInt(slider.value) || 8;
            const modifier = getAbilityModifier(score);
            
            valueDisplay.textContent = score;
            modDisplay.textContent = modifier >= 0 ? `+${modifier}` : `${modifier}`;
        }
    });
}

// Calculate point buy costs
function calculatePointBuyCost(score) {
    if (score < 8) return 0;
    if (score > 15) return POINT_BUY_COSTS[15] + (score - 15) * 2; // Each point above 15 costs 2
    return POINT_BUY_COSTS[score] || 0;
}

// Update point buy costs and remaining points (Updated for sliders)
function updateStatCosts() {
    const stats = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
    
    // Update modifiers first
    updateStatModifiers();
    
    if (currentStatMethod !== 'pointbuy') {
        // Hide cost displays for non-point-buy methods
        stats.forEach(stat => {
            const costDisplay = document.getElementById(stat + 'Cost');
            if (costDisplay) {
                costDisplay.style.display = 'none';
            }
        });
        return;
    }

    // Show cost displays for point buy
    stats.forEach(stat => {
        const costDisplay = document.getElementById(stat + 'Cost');
        if (costDisplay) {
            costDisplay.style.display = 'block';
        }
    });

    let totalCost = 0;
    stats.forEach(stat => {
        const slider = document.getElementById(stat);
        const costDisplay = document.getElementById(stat + 'Cost');
        
        if (slider && costDisplay) {
            const score = parseInt(slider.value) || 8;
            const cost = calculatePointBuyCost(score);
            totalCost += cost;
            costDisplay.textContent = `Cost: ${cost}`;
        }
    });

    const remainingPoints = 27 - totalCost;
    const pointsDisplay = document.getElementById('pointsRemaining');
    
    if (pointsDisplay) {
        pointsDisplay.textContent = remainingPoints;
        pointsDisplay.style.color = remainingPoints < 0 ? '#9b3c24' : remainingPoints === 0 ? '#d3b279' : '#646450';
    }

    // Update slider constraints based on remaining points
    updateSliderConstraints(remainingPoints);
}

// Update slider constraints based on remaining points
function updateSliderConstraints(remainingPoints) {
    if (currentStatMethod !== 'pointbuy') return;

    const stats = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
    
    stats.forEach(stat => {
        const slider = document.getElementById(stat);
        if (!slider) return;
        
        const currentScore = parseInt(slider.value) || 8;
        let maxAllowed = 15;
        
        // Calculate maximum value this slider can have based on remaining points
        for (let testValue = currentScore + 1; testValue <= 15; testValue++) {
            const additionalCost = calculatePointBuyCost(testValue) - calculatePointBuyCost(currentScore);
            if (additionalCost > remainingPoints) {
                maxAllowed = testValue - 1;
                break;
            }
        }
        
        slider.max = maxAllowed;
        
        // Disable slider if no points remaining and at minimum
        slider.disabled = remainingPoints < 0;
    });
    
    // Update point display colors
    const pointsDisplay = document.getElementById('pointsRemaining');
    if (pointsDisplay) {
        pointsDisplay.textContent = remainingPoints;
        pointsDisplay.style.color = remainingPoints < 0 ? '#9b3c24' : remainingPoints === 0 ? '#d3b279' : '#646450';
    }
}

// Set stat generation method (Updated for sliders)
function setStatMethod(method) {
    currentStatMethod = method;
    
    // Update button appearances
    document.querySelectorAll('.method-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    document.querySelector(`.method-btn[onclick*="${method}"]`)?.classList.add('active');

    const stats = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
    const pointBuyInfo = document.querySelector('.point-buy-info');
    
    switch (method) {
        case 'pointbuy':
            // Reset to point buy defaults
            stats.forEach(stat => {
                const slider = document.getElementById(stat);
                if (slider) {
                    slider.value = 8;
                    slider.min = 8;
                    slider.max = 15;
                    slider.disabled = false;
                }
            });
            if (pointBuyInfo) pointBuyInfo.style.display = 'block';
            break;
            
        case 'standard':
            // Apply standard array
            if (pointBuyInfo) pointBuyInfo.style.display = 'none';
            const shuffledArray = [...STANDARD_ARRAY].sort(() => Math.random() - 0.5);
            stats.forEach((stat, index) => {
                const slider = document.getElementById(stat);
                if (slider) {
                    slider.value = shuffledArray[index];
                    slider.min = 3;
                    slider.max = 20;
                    slider.disabled = true;
                }
            });
            break;
            
        case 'roll':
            // Roll 4d6 drop lowest for each stat
            if (pointBuyInfo) pointBuyInfo.style.display = 'none';
            stats.forEach(stat => {
                const rolls = [1, 2, 3, 4].map(() => Math.floor(Math.random() * 6) + 1);
                rolls.sort((a, b) => b - a); // Sort descending
                const total = rolls.slice(0, 3).reduce((a, b) => a + b, 0); // Take top 3
                const slider = document.getElementById(stat);
                if (slider) {
                    slider.value = total;
                    slider.min = 3;
                    slider.max = 20;
                    slider.disabled = true;
                }
            });
            break;
            
        case 'manual':
            // Allow manual entry
            if (pointBuyInfo) pointBuyInfo.style.display = 'none';
            stats.forEach(stat => {
                const slider = document.getElementById(stat);
                if (slider) {
                    slider.min = 3;
                    slider.max = 20;
                    slider.disabled = false;
                }
            });
            break;
    }
    
    updateStatCosts();
}

/* ==========================================================================
   Scene Management - NEW SECTION
   ========================================================================== */

// Automatically create a scene for new campaigns or join existing ones
async function ensureActiveScene() {
    if (!currentCampaign || !currentPlayer) {
        console.error('Cannot ensure scene: Missing campaign or player');
        return null;
    }

    try {
        console.log('🎬 Ensuring active scene for campaign:', currentCampaign.id);
        
        // First, try to get existing scenes
        const response = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/scenes`, {
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            }
        });

        if (response.ok) {
            const scenes = await response.json();
            console.log('Found scenes:', scenes.length, scenes);
            
            // Look for an active general scene - use lowercase 'exploration' to match the enum
            let activeScene = scenes.find(scene => scene.is_active && 
                (scene.scene_type === 'exploration' || scene.scene_type === 'EXPLORATION'));
            
            if (activeScene) {
                console.log('✅ Found existing active scene:', activeScene.id);
                currentScene = activeScene;
                updateSceneInfo(activeScene);
                return activeScene;
            }
        } else {
            console.log('Failed to get existing scenes:', response.status, await response.text());
        }
        
        // If no active scene exists, create one
        console.log('🎭 Creating new scene for campaign');
        const createResponse = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/scenes`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                name: 'Main Adventure',
                description: 'The main adventure scene where the party begins their journey.',
                scene_type: 'exploration',  // Use lowercase to match SceneType enum
                player_ids: [currentPlayer.player_id]  // Include current player ID
            })
        });

        console.log('Create scene response status:', createResponse.status);

        if (createResponse.ok) {
            const newScene = await createResponse.json();
            console.log('✅ Created new scene:', newScene);
            
            currentScene = {
                id: newScene.scene_id || newScene.id,
                name: 'Main Adventure',
                description: 'The main adventure scene where the party begins their journey.',
                is_active: true,
                scene_type: 'exploration'
            };
            
            updateSceneInfo(currentScene);
            addLogEntry('system', '🎭 Joined the main adventure scene!');
            return currentScene;
        } else {
            const errorText = await createResponse.text();
            console.error('Failed to create scene:', createResponse.status, errorText);
            
            // Check if the error is about DM permissions
            if (createResponse.status === 403) {
                addLogEntry('system', '🎭 Only the DM can create scenes. Looking for existing scenes to join...');
                // Fallback: create a simple scene object without backend creation
                currentScene = {
                    id: 'local-scene-' + Date.now(),
                    name: 'Player Session',
                    description: 'A local play session for individual players.',
                    is_active: true,
                    scene_type: 'exploration'
                };
                updateSceneInfo(currentScene);
                addLogEntry('system', '🎭 Started local play session. Actions may not sync with other players.');
                return currentScene;
            } else {
                addLogEntry('system', `❌ Failed to create scene: ${errorText}`);
                throw new Error(`Failed to create scene: ${createResponse.status} - ${errorText}`);
            }
        }
        
    } catch (error) {
        console.error('❌ Failed to ensure active scene:', error);
        addLogEntry('system', `⚠️ Could not join or create a scene: ${error.message}. Creating local session...`);
        
        // Fallback: create a local scene for single-player mode
        currentScene = {
            id: 'local-scene-' + Date.now(),
            name: 'Solo Adventure',
            description: 'A single-player adventure session.',
            is_active: true,
            scene_type: 'exploration'
        };
        updateSceneInfo(currentScene);
        addLogEntry('system', '🎭 Started solo adventure mode. Some multiplayer features may not work.');
        return currentScene;
    }
}

// Update the scene info display
function updateSceneInfo(scene) {
    const sceneInfo = document.getElementById('sceneInfo');
    const sceneName = document.getElementById('sceneName');
    const sceneDescription = document.getElementById('sceneDescription');

    if (sceneInfo && scene) {
        sceneInfo.style.display = 'block';
        if (sceneName) sceneName.textContent = scene.name || 'Current Adventure';
        if (sceneDescription) {
            sceneDescription.textContent = scene.description || 
                'You find yourselves in a mysterious tavern called The Prancing Pony. The atmosphere is thick with smoke and the scent of ale. Local patrons whisper about strange happenings in the nearby forest.';
        }
    }
}

/* ==========================================================================
   Initialization
   ========================================================================== */

// Initialize the game
document.addEventListener('DOMContentLoaded', function () {
    console.log('🎲 Initializing AI D&D Game...');
    
    initializeAuth();
    setupEventListeners();
    
    // Load current campaign and player from localStorage if available
    loadCurrentCampaignFromStorage();
    loadCurrentPlayerFromStorage();
    
    // Only show campaign modal if we're on the game page and no campaign is selected
    if (window.location.pathname === '/game' && !currentCampaign) {
        showCampaignModal();
    }
    
    // Add event listeners for stat inputs if they exist
    const statInputs = document.querySelectorAll('.stat-input');
    statInputs.forEach(input => {
        input.addEventListener('input', updateStatCosts);
        input.addEventListener('change', updateStatCosts);
    });
    
    console.log('✅ Game initialization complete');
});

// Setup event listeners
function setupEventListeners() {
    console.log('🔧 Setting up event listeners...');
    
    // Handle Enter key in action input
    const actionInput = document.getElementById('actionInput');
    if (actionInput) {
        actionInput.addEventListener('keydown', function (event) {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                sendAction();
            }
        });
        console.log('✅ Action input Enter key handler set up');
    }

    // Handle checkbox exclusivity for advantage/disadvantage
    const advantageCheck = document.getElementById('advantageCheck');
    const disadvantageCheck = document.getElementById('disadvantageCheck');

    if (advantageCheck) {
        advantageCheck.addEventListener('change', function () {
            if (this.checked && disadvantageCheck) {
                disadvantageCheck.checked = false;
            }
        });
    }

    if (disadvantageCheck) {
        disadvantageCheck.addEventListener('change', function () {
            if (this.checked && advantageCheck) {
                advantageCheck.checked = false;
            }
        });
    }

    // Close modals when clicking outside
    window.onclick = function (event) {
        const modals = document.querySelectorAll('.modal');
        modals.forEach(modal => {
            if (event.target === modal) {
                modal.style.display = 'none';
            }
        });
    }
    
    console.log('✅ Event listeners set up complete');
}

/* ==========================================================================
   Campaign State Management
   ========================================================================== */

// Save current campaign to localStorage
function saveCurrentCampaignToStorage() {
    if (currentCampaign) {
        localStorage.setItem('currentCampaign', JSON.stringify(currentCampaign));
        console.log('Saved campaign to localStorage:', currentCampaign);
    }
}

// Load current campaign from localStorage
function loadCurrentCampaignFromStorage() {
    const savedCampaign = localStorage.getItem('currentCampaign');
    if (savedCampaign) {
        try {
            currentCampaign = JSON.parse(savedCampaign);
            console.log('Loaded campaign from localStorage:', currentCampaign);
            
            // Update UI if campaign name element exists
            const campaignNameElement = document.getElementById('campaignName');
            if (campaignNameElement && currentCampaign) {
                campaignNameElement.textContent = currentCampaign.name;
            }
            
            return true;
        } catch (e) {
            console.error('Failed to parse saved campaign:', e);
            localStorage.removeItem('currentCampaign');
        }
    }
    return false;
}

// Save current player to localStorage
function saveCurrentPlayerToStorage() {
    if (currentPlayer) {
        localStorage.setItem('currentPlayer', JSON.stringify(currentPlayer));
        console.log('Saved player to localStorage:', currentPlayer);
    }
}

// Load current player from localStorage
function loadCurrentPlayerFromStorage() {
    const savedPlayer = localStorage.getItem('currentPlayer');
    if (savedPlayer) {
        try {
            currentPlayer = JSON.parse(savedPlayer);
            console.log('Loaded player from localStorage:', currentPlayer);
            return true;
        } catch (e) {
            console.error('Failed to parse saved player:', e);
            localStorage.removeItem('currentPlayer');
        }
    }
    return false;
}

// Clear current campaign
function clearCurrentCampaign() {
    currentCampaign = null;
    currentCharacter = null;
    currentScene = null;
    localStorage.removeItem('currentCampaign');
    localStorage.removeItem('currentCharacter');
    
    const campaignNameElement = document.getElementById('campaignName');
    if (campaignNameElement) {
        campaignNameElement.textContent = 'AI D&D Game';
    }
}

/* ==========================================================================
   Authentication
   ========================================================================== */

// Enhanced authentication with better error handling
async function initializeAuth() {
    try {
        console.log('🔐 Initializing authentication...');
        
        // Try to get or create a demo token
        const response = await fetch('/demo/login?username=demo_player', {
            method: 'POST'
        });

        console.log('Auth response status:', response.status);
        
        if (response.ok) {
            const data = await response.json();
            console.log('Auth successful, received data:', data);
            
            authToken = data.token;
            localStorage.setItem('authToken', authToken);
            
            // IMPORTANT: Store the player information
            currentPlayer = {
                player_id: data.player_id,
                username: data.username
            };
            saveCurrentPlayerToStorage();
            
            updateConnectionStatus('authenticated', 'Authenticated');
            return true;
        } else {
            const errorText = await response.text();
            console.error('Auth response error:', response.status, errorText);
            throw new Error(`Authentication failed: ${response.status}`);
        }
    } catch (error) {
        console.error('Auth failed:', error);
        updateConnectionStatus('offline', 'Authentication Failed');
        
        // Fallback: try to use existing token if available
        const storedToken = localStorage.getItem('authToken');
        if (storedToken && storedToken !== 'demo-token') {
            console.log('Using stored token as fallback');
            authToken = storedToken;
            updateConnectionStatus('authenticated', 'Using Cached Auth');
            return true;
        }
        
        return false;
    }
}

// Connection status
function updateConnectionStatus(status, message) {
    const statusElement = document.getElementById('connectionStatus');
    if (!statusElement) return;

    const indicator = statusElement.querySelector('.status-indicator');

    if (indicator) {
        indicator.className = `status-indicator status-${status === 'connected' ? 'online' : 'offline'}`;
    }
    statusElement.innerHTML = `${indicator?.outerHTML || ''}${message}`;
}

/* ==========================================================================
   WebSocket Management - ENHANCED WITH SCENE SUPPORT
   ========================================================================== */

// WebSocket connection
function connectWebSocket(campaignId, playerId) {
    if (websocket) {
        console.log('Closing existing websocket connection');
        websocket.close();
        websocket = null;
    }

    console.log('Attempting to connect WebSocket:', { campaignId, playerId, authToken: authToken ? authToken.substring(0, 10) + '...' : 'none' });

    const wsUrl = `${WS_BASE}/${campaignId}/${playerId}?token=${authToken}`;
    console.log('WebSocket URL:', wsUrl);
    
    websocket = new WebSocket(wsUrl);

    websocket.onopen = async function () {
        console.log('WebSocket connected successfully');
        updateConnectionStatus('connected', 'Connected');
        addLogEntry('system', '✅ Connected to campaign! Setting up your adventure...');
        
        // Ensure we have an active scene after connecting
        await ensureActiveScene();
    };

    websocket.onmessage = function (event) {
        console.log('WebSocket message received:', event.data);
        try {
            const message = JSON.parse(event.data);
            handleWebSocketMessage(message);
        } catch (error) {
            console.error('Failed to parse WebSocket message:', error);
        }
    };

    websocket.onclose = function (event) {
        console.log('WebSocket closed:', event.code, event.reason);
        updateConnectionStatus('offline', 'Disconnected');
        addLogEntry('system', '❌ Disconnected from campaign.');
        
        // Log close reason for debugging
        if (event.code === 4001) {
            console.error('WebSocket closed due to authentication error:', event.reason);
            addLogEntry('system', `❌ Connection failed: ${event.reason}`);
        } else if (event.code === 1011) {
            console.error('WebSocket closed due to server error:', event.reason);
            addLogEntry('system', `❌ Server error: ${event.reason}`);
        }
    };

    websocket.onerror = function (error) {
        console.error('WebSocket error:', error);
        updateConnectionStatus('offline', 'Connection Error');
        addLogEntry('system', '❌ WebSocket connection error. Check console for details.');
    };
}

// Test WebSocket connection function
async function testWebSocketConnection() {
    if (!currentCampaign || !currentPlayer || !currentCharacter) {
        addLogEntry('system', '⚠️ Cannot test connection: Missing campaign, player, or character information.');
        return;
    }
    
    addLogEntry('system', '🔍 Testing WebSocket connection...');
    
    // Send a test ping if connected
    if (websocket && websocket.readyState === WebSocket.OPEN) {
        try {
            websocket.send(JSON.stringify({
                type: 'chat',
                message: '🔍 Connection test message'
            }));
            addLogEntry('system', '✅ WebSocket connection test sent.');
        } catch (error) {
            addLogEntry('system', '❌ Failed to send test message: ' + error.message);
        }
    } else {
        addLogEntry('system', '❌ WebSocket not connected. Attempting to reconnect...');
        connectWebSocket(currentCampaign.id, currentPlayer.player_id);
    }
}

/* ==========================================================================
   Game Log Management
   ========================================================================== */

// Add entry to game log
function addLogEntry(type, content, timestamp = null) {
    const gameLog = document.getElementById('gameLog');
    if (!gameLog) return;

    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;

    const time = timestamp ? new Date(timestamp).toLocaleTimeString() : new Date().toLocaleTimeString();

    entry.innerHTML = `
        <div class="log-timestamp">${time}</div>
        <div class="log-content">${content}</div>
    `;

    gameLog.appendChild(entry);
    gameLog.scrollTop = gameLog.scrollHeight;
}

/* ==========================================================================
   Campaign Management - ENHANCED
   ========================================================================== */

async function loadCampaigns() {
    const campaignList = document.getElementById('campaignList');
    if (!campaignList) return;

    try {
        campaignList.innerHTML = '<div class="loading">Loading campaigns...</div>';
        
        console.log('Loading campaigns with token:', authToken ? authToken.substring(0, 10) + '...' : 'no token');
        
        const response = await fetch(`${API_BASE}/campaigns`, {
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            }
        });

        console.log('Load campaigns response status:', response.status);

        if (!response.ok) {
            if (response.status === 401) {
                // Try to refresh auth and retry
                console.log('Auth token expired, refreshing...');
                const authSuccess = await initializeAuth();
                if (authSuccess) {
                    // Retry with new token
                    return await loadCampaigns();
                }
            }
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const campaigns = await response.json();
        console.log('Loaded campaigns:', campaigns.length);
        displayCampaigns(campaigns);
        
    } catch (error) {
        console.error('Failed to load campaigns:', error);
        
        let errorMessage = 'Failed to load campaigns. ';
        if (error.message.includes('401')) {
            errorMessage += 'Authentication issue. Please refresh the page.';
        } else if (error.message.includes('500')) {
            errorMessage += 'Server error. Please try again later.';
        } else {
            errorMessage += 'Please check your connection and try again.';
        }
        
        campaignList.innerHTML = `<p style="color: #e74c3c;">${errorMessage}</p>`;
    }
}

function displayCampaigns(campaigns) {
    const campaignList = document.getElementById('campaignList');
    if (!campaignList) return;

    if (campaigns.length === 0) {
        campaignList.innerHTML = '<p>No campaigns found. Create your first campaign!</p>';
        return;
    }

    const html = campaigns.map(campaign => `
        <div class="player-item" style="cursor: pointer; margin-bottom: 10px;" onclick="selectCampaign('${campaign.id}', '${campaign.name.replace(/'/g, "\\'")}')">
            <div style="flex: 1;">
                <strong>${campaign.name}</strong>
                <div style="font-size: 0.9rem; color: #666;">${campaign.description}</div>
                <div style="font-size: 0.8rem; color: #999;">
                    ${campaign.player_count} players • Created: ${new Date(campaign.created_at).toLocaleDateString()}
                </div>
            </div>
            <div class="status-indicator ${campaign.is_active ? 'status-online' : 'status-offline'}"></div>
        </div>
    `).join('');

    campaignList.innerHTML = html;
}

async function selectCampaign(campaignId, campaignName) {
    console.log(`Selecting campaign: ${campaignName} (${campaignId})`);
    
    currentCampaign = { id: campaignId, name: campaignName };
    
    // Save to localStorage
    saveCurrentCampaignToStorage();
    
    // Update UI
    const campaignNameElement = document.getElementById('campaignName');
    if (campaignNameElement) {
        campaignNameElement.textContent = campaignName;
    }

    closeCampaignModal();

    // If we're on the game page, continue to character selection
    if (window.location.pathname === '/game') {
        await loadCharacters(campaignId);
        showCharacterModal();
    } else {
        // If we're on dashboard, show success message
        alert(`Campaign "${campaignName}" selected! Navigate to the game to continue.`);
    }
}

async function createCampaign(event) {
    event.preventDefault();

    const nameInput = document.getElementById('campaignNameInput');
    const descInput = document.getElementById('campaignDescInput');

    if (!nameInput || !descInput) return;

    const name = nameInput.value.trim();
    const description = descInput.value.trim();

    // Validate inputs
    if (!name) {
        alert('Campaign name is required.');
        return;
    }

    if (name.length > 100) {
        alert('Campaign name must be less than 100 characters.');
        return;
    }

    if (description.length > 1000) {
        alert('Campaign description must be less than 1000 characters.');
        return;
    }

    try {
        // Show loading state
        const createButton = document.querySelector('#createCampaignForm button[type="submit"]');
        if (createButton) {
            const originalText = createButton.textContent;
            createButton.textContent = 'Creating...';
            createButton.disabled = true;
        }

        console.log('Creating campaign:', { name, description });

        const response = await fetch(`${API_BASE}/campaigns`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ name, description })
        });

        console.log('Response status:', response.status);
        
        const responseText = await response.text();
        console.log('Response text:', responseText);

        let result;
        try {
            result = JSON.parse(responseText);
        } catch (parseError) {
            console.error('Failed to parse response JSON:', parseError);
            throw new Error(`Server returned invalid JSON: ${responseText.substring(0, 200)}`);
        }

        if (!response.ok) {
            const errorMessage = result.detail || result.message || `HTTP ${response.status}: ${response.statusText}`;
            console.error('Campaign creation failed:', errorMessage);
            throw new Error(errorMessage);
        }

        console.log('Campaign created successfully:', result);
        
        // IMPORTANT: Set the newly created campaign as current
        if (result.campaign_id) {
            currentCampaign = { id: result.campaign_id, name: name };
            saveCurrentCampaignToStorage();
            
            // Update UI
            const campaignNameElement = document.getElementById('campaignName');
            if (campaignNameElement) {
                campaignNameElement.textContent = name;
            }
        }
        
        // Reset form and close modal
        closeCreateCampaignModal();
        
        // Refresh campaigns list
        await loadCampaigns();
        
        // Show success message with options
        const shouldGoToGame = confirm(`Campaign "${name}" created successfully!\n\nWould you like to go to the game now to create a character?`);
        
        if (shouldGoToGame) {
            // Navigate to game page
            window.location.href = '/game';
        } else {
            // Show log entry if available
            if (typeof addLogEntry === 'function') {
                addLogEntry('system', `Campaign "${name}" created successfully!`);
            }
        }

    } catch (error) {
        console.error('Failed to create campaign:', error);
        
        let errorMessage = 'Failed to create campaign. ';
        
        if (error.message.includes('401')) {
            errorMessage += 'Authentication failed. Please refresh the page and try again.';
            // Refresh auth token
            await initializeAuth();
        } else if (error.message.includes('403')) {
            errorMessage += 'Permission denied. You may not have the required permissions.';
        } else if (error.message.includes('400')) {
            errorMessage += 'Invalid request. Please check your input and try again.';
        } else if (error.message.includes('500')) {
            errorMessage += 'Server error. Please try again later.';
        } else {
            errorMessage += error.message || 'Please try again.';
        }
        
        alert(errorMessage);
        
    } finally {
        // Reset button state
        const createButton = document.querySelector('#createCampaignForm button[type="submit"]');
        if (createButton) {
            createButton.textContent = 'Create Campaign';
            createButton.disabled = false;
        }
    }
}

/* ==========================================================================
   Character Management - ENHANCED WITH ENUM MAPPING
   ========================================================================== */

// Mapping from HTML form values to backend enum values
const RACE_MAPPING = {
    'HUMAN': 'Human',
    'ELF': 'Elf',
    'DWARF': 'Dwarf',
    'HALFLING': 'Halfling',
    'DRAGONBORN': 'Dragonborn',
    'GNOME': 'Gnome',
    'HALF_ELF': 'Half-Elf',
    'HALF_ORC': 'Half-Orc',
    'TIEFLING': 'Tiefling'
};

const CLASS_MAPPING = {
    'BARBARIAN': 'Barbarian',
    'BARD': 'Bard',
    'CLERIC': 'Cleric',
    'DRUID': 'Druid',
    'FIGHTER': 'Fighter',
    'MONK': 'Monk',
    'PALADIN': 'Paladin',
    'RANGER': 'Ranger',
    'ROGUE': 'Rogue',
    'SORCERER': 'Sorcerer',
    'WARLOCK': 'Warlock',
    'WIZARD': 'Wizard'
};

async function loadCharacters(campaignId = null) {
    if (!campaignId && !currentCampaign) {
        console.error('No campaign specified for loading characters');
        return;
    }

    const cId = campaignId || currentCampaign.id;
    const characterList = document.getElementById('characterList');
    
    if (characterList) {
        characterList.innerHTML = '<div class="loading">Loading characters...</div>';
    }

    try {
        console.log('Loading characters for campaign:', cId);
        
        const response = await fetch(`${API_BASE}/campaigns/${cId}/characters`, {
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const characters = await response.json();
        console.log('Loaded characters:', characters.length);
        displayCharacters(characters);
    } catch (error) {
        console.error('Failed to load characters:', error);
        if (characterList) {
            characterList.innerHTML = '<p style="color: #e74c3c;">Failed to load characters. Please try again.</p>';
        }
    }
}

function displayCharacters(characters) {
    const characterList = document.getElementById('characterList');
    if (!characterList) return;

    if (characters.length === 0) {
        characterList.innerHTML = '<p>No characters found. Create your first character!</p>';
        return;
    }

    const html = characters.map(character => {
        const strMod = character.stats?.strength ? getAbilityModifier(character.stats.strength) : 0;
        const dexMod = character.stats?.dexterity ? getAbilityModifier(character.stats.dexterity) : 0;
        const conMod = character.stats?.constitution ? getAbilityModifier(character.stats.constitution) : 0;
        
        return `
            <div class="player-item" style="cursor: pointer; margin-bottom: 10px;" onclick="selectCharacter('${character.id}', '${character.name.replace(/'/g, "\\'")}')">
                <div style="flex: 1;">
                    <strong>${character.name}</strong>
                    <div style="font-size: 0.9rem; color: #666;">
                        Level ${character.level} ${character.race} ${character.character_class}
                    </div>
                    <div style="font-size: 0.8rem; color: #999;">
                        HP: ${character.current_hp}/${character.max_hp} • AC: ${character.armor_class} • Speed: ${character.speed}ft
                    </div>
                    ${character.stats ? `
                        <div style="font-size: 0.75rem; color: #888; margin-top: 2px;">
                            STR: ${character.stats.strength}(${strMod >= 0 ? '+' : ''}${strMod}) 
                            DEX: ${character.stats.dexterity}(${dexMod >= 0 ? '+' : ''}${dexMod}) 
                            CON: ${character.stats.constitution}(${conMod >= 0 ? '+' : ''}${conMod})
                        </div>
                    ` : ''}
                </div>
            </div>
        `;
    }).join('');

    characterList.innerHTML = html;
}

async function selectCharacter(characterId, characterName) {
    console.log(`Selecting character: ${characterName} (${characterId})`);
    
    currentCharacter = { id: characterId, name: characterName };
    
    // Save to localStorage
    localStorage.setItem('currentCharacter', JSON.stringify(currentCharacter));

    // Update character display
    updateCharacterInfo();

    closeCharacterModal();

    // Connect to WebSocket if on game page - WITH BETTER ERROR HANDLING
    if (window.location.pathname === '/game' && currentCampaign && currentPlayer) {
        console.log('Connecting WebSocket with:', {
            campaignId: currentCampaign.id,
            playerId: currentPlayer.player_id,
            characterName: characterName
        });
        
        connectWebSocket(currentCampaign.id, currentPlayer.player_id);
        refreshPlayersList();
        
        addLogEntry('system', `🎭 Welcome back, ${characterName}! You're ready to begin your adventure.`);
        addLogEntry('system', `💡 Type your actions and click "Send Action" to interact with the DM, or "Send Chat" to talk to other players.`);
        addLogEntry('system', `🎬 Scenes are optional - use them for advanced multiplayer features like split parties.`);
        
    } else if (!currentPlayer) {
        console.error('Cannot connect WebSocket: No current player information available');
        addLogEntry('system', '⚠️ Error: Player information not available. Please refresh the page.');
    } else if (!currentCampaign) {
        console.error('Cannot connect WebSocket: No current campaign selected');
        addLogEntry('system', '⚠️ Error: No campaign selected. Please select a campaign first.');
    }
}

// Enhanced character creation function to get values from sliders
async function createCharacter(event) {
    event.preventDefault();

    if (!currentCampaign) {
        alert('Please select a campaign first.');
        console.error('No campaign selected for character creation');
        return;
    }

    const name = document.getElementById('characterNameInput')?.value;
    const raceKey = document.getElementById('characterRaceInput')?.value;
    const classKey = document.getElementById('characterClassInput')?.value;
    const background = document.getElementById('characterBackgroundInput')?.value || '';
    const personality = document.getElementById('characterPersonalityInput')?.value || '';

    // Get ability scores from sliders
    const stats = {
        strength: parseInt(document.getElementById('strength')?.value) || 10,
        dexterity: parseInt(document.getElementById('dexterity')?.value) || 10,
        constitution: parseInt(document.getElementById('constitution')?.value) || 10,
        intelligence: parseInt(document.getElementById('intelligence')?.value) || 10,
        wisdom: parseInt(document.getElementById('wisdom')?.value) || 10,
        charisma: parseInt(document.getElementById('charisma')?.value) || 10
    };

    // Get additional stats
    const maxHp = parseInt(document.getElementById('hitPointsInput')?.value) || 10;
    const armorClass = parseInt(document.getElementById('armorClassInput')?.value) || 10;
    const speed = parseInt(document.getElementById('speedInput')?.value) || 30;
    const level = parseInt(document.getElementById('levelInput')?.value) || 1;

    if (!name || !raceKey || !classKey) {
        alert('Please fill in all required fields (Name, Race, and Class).');
        return;
    }

    // Validate point buy if using that method
    if (currentStatMethod === 'pointbuy') {
        const remainingPoints = parseInt(document.getElementById('pointsRemaining')?.textContent || '0');
        if (remainingPoints < 0) {
            alert('You have exceeded your point buy allowance. Please adjust your ability scores.');
            return;
        }
    }

    // Map form values to backend enum values
    const race = RACE_MAPPING[raceKey];
    const character_class = CLASS_MAPPING[classKey];

    if (!race || !character_class) {
        alert('Invalid race or class selected. Please try again.');
        console.error('Mapping failed:', { raceKey, race, classKey, character_class });
        return;
    }

    try {
        // Show loading state
        const createButton = document.querySelector('.modal-footer .btn-primary');
        if (createButton) {
            createButton.textContent = 'Creating...';
            createButton.disabled = true;
        }

        console.log('Creating character with stats:', { name, race, character_class, stats, maxHp, armorClass, speed, level });
        
        const requestBody = {
            name,
            race,
            character_class,
            background,
            personality,
            backstory: personality,
            stats: stats,
            max_hp: maxHp,
            current_hp: maxHp,
            armor_class: armorClass,
            speed: speed,
            level: level
        };

        console.log('Request body:', JSON.stringify(requestBody, null, 2));
        
        const response = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/characters`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(requestBody)
        });

        console.log('Character creation response status:', response.status);

        if (!response.ok) {
            const responseText = await response.text();
            console.error('Character creation failed:', response.status, responseText);
            
            let errorData;
            try {
                errorData = JSON.parse(responseText);
            } catch (parseError) {
                throw new Error(`HTTP ${response.status}: ${responseText.substring(0, 200)}`);
            }
            
            const errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}`;
            throw new Error(errorMessage);
        }

        const result = await response.json();
        console.log('Character created successfully:', result);
        
        // Automatically select the newly created character
        if (result.character_id) {
            currentCharacter = { id: result.character_id, name: name };
            localStorage.setItem('currentCharacter', JSON.stringify(currentCharacter));
            updateCharacterInfo();
        }
        
        closeCreateCharacterModal();
        await loadCharacters();
        
        addLogEntry('system', `Character "${name}" created successfully! Welcome to the adventure!`);
        
        // Show success message with stats summary
        const statSummary = Object.entries(stats)
            .map(([stat, value]) => `${stat.charAt(0).toUpperCase() + stat.slice(1)}: ${value} (${getAbilityModifier(value) >= 0 ? '+' : ''}${getAbilityModifier(value)})`)
            .join('\n');
        
        alert(`Character "${name}" created successfully!\n\nAbility Scores:\n${statSummary}\n\nYou're ready to begin your adventure!`);

    } catch (error) {
        console.error('Failed to create character:', error);
        
        let errorMessage = 'Failed to create character. ';
        if (error.message.includes('422')) {
            errorMessage += 'Invalid data provided. Please check your inputs and try again.';
        } else if (error.message.includes('401')) {
            errorMessage += 'Authentication failed. Please refresh the page.';
        } else if (error.message.includes('404')) {
            errorMessage += 'Campaign not found. Please select a valid campaign.';
        } else if (error.message.includes('400')) {
            errorMessage += 'Bad request. Please check your data and try again.';
        } else if (error.message.includes('500')) {
            errorMessage += 'Server error. Please try again later.';
        } else {
            errorMessage += error.message || 'Please try again.';
        }
        
        alert(errorMessage);
        
    } finally {
        // Reset button state
        const createButton = document.querySelector('.modal-footer .btn-primary');
        if (createButton) {
            createButton.textContent = 'Create Character';
            createButton.disabled = false;
        }
    }
}

/* ==========================================================================
   Game Actions - ENHANCED WITH SCENE CHECKING
   ========================================================================== */

async function sendAction() {
    console.log('🎯 sendAction() called');
    
    const actionInput = document.getElementById('actionInput');
    if (!actionInput) {
        console.error('❌ actionInput element not found');
        return;
    }

    const action = actionInput.value.trim();
    console.log('Action to send:', action);

    if (!action) {
        console.log('❌ No action entered');
        return;
    }
    if (!currentCampaign) {
        alert('Please select a campaign first.');
        console.error('❌ No current campaign');
        return;
    }
    if (!currentCharacter) {
        alert('Please select or create a character first.');
        console.error('❌ No current character');
        return;
    }

    // Scene is now optional - if we have one, great! If not, that's fine too.
    if (!currentScene) {
        console.log('💡 No active scene - proceeding with campaign-level interaction');
    }

    try {
        // Send via WebSocket if connected
        if (websocket && websocket.readyState === WebSocket.OPEN) {
            console.log('✅ Sending game action via WebSocket:', action);
            websocket.send(JSON.stringify({
                type: 'game_action',
                description: action
            }));
            
            // Add immediate feedback to the log
            addLogEntry('player-action', `⚔️ ${currentCharacter.name}: ${action}`);
        } else {
            console.log('⚠️ WebSocket not connected, adding local log entry only');
            addLogEntry('player-action', `⚔️ ${currentCharacter.name}: ${action}`);
            addLogEntry('system', '⚠️ Not connected to campaign - action saved locally');
        }

        // Always trigger AI response via REST API (works with or without scenes)
        try {
            const aiRequestBody = {
                action_description: action,
                target_players: null,
                private: false
            };
            
            console.log('🤖 Sending AI request:', JSON.stringify(aiRequestBody, null, 2));
            
            const response = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/ai/action`, {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${authToken}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(aiRequestBody)
            });

            console.log('✅ AI action response status:', response.status);

            if (!response.ok) {
                const errorText = await response.text();
                console.error('❌ AI response failed:', response.status, errorText);
                
                // Try to parse error details
                let errorDetail = errorText;
                try {
                    const errorJson = JSON.parse(errorText);
                    errorDetail = errorJson.detail || errorJson.message || errorText;
                } catch (e) {
                    // Use raw text if not JSON
                }
                
                addLogEntry('system', `❌ DM response failed (${response.status}): ${errorDetail}`);
                
                // Provide specific troubleshooting based on error code
                if (response.status === 400) {
                    addLogEntry('system', '💡 Check that you\'re in a campaign with a character selected.');
                } else if (response.status === 422) {
                    addLogEntry('system', '💡 Data validation error. Check that all required fields are present.');
                } else if (response.status === 404) {
                    addLogEntry('system', '💡 Campaign not found. Try refreshing and rejoining.');
                } else if (response.status === 500) {
                    addLogEntry('system', '💡 Server error. The AI engine may not be properly configured.');
                }
            } else {
                // Success - the AI response will come via WebSocket
                addLogEntry('system', '✅ DM response requested successfully - waiting for response');
            }
        } catch (aiError) {
            console.error('❌ Failed to request AI response:', aiError);
            addLogEntry('system', `❌ Failed to request DM response: ${aiError.message}`);
        }
        
        actionInput.value = '';

    } catch (error) {
        console.error('❌ Failed to send action:', error);
        addLogEntry('system', 'Failed to send action. Please try again.');
    }
}

async function sendChat() {
    console.log('💬 sendChat() called');
    
    const actionInput = document.getElementById('actionInput');
    if (!actionInput) {
        console.error('❌ actionInput element not found');
        return;
    }

    const message = actionInput.value.trim();
    console.log('Chat message to send:', message);

    if (!message) {
        console.log('❌ No message entered');
        return;
    }
    if (!currentCharacter) {
        alert('Please select or create a character first.');
        console.error('❌ No current character');
        return;
    }

    // Scene is optional for chat too
    if (!currentScene) {
        console.log('💡 No active scene - proceeding with campaign-level chat');
    }

    if (!websocket || websocket.readyState !== WebSocket.OPEN) {
        console.log('⚠️ WebSocket not connected, adding local log entry');
        addLogEntry('player-action', `💬 ${currentCharacter.name}: ${message}`);
        addLogEntry('system', '⚠️ Not connected to campaign - message saved locally only');
        actionInput.value = '';
        return;
    }

    try {
        console.log('✅ Sending chat message via WebSocket:', message);
        
        // Send the chat message via WebSocket
        websocket.send(JSON.stringify({
            type: 'chat',
            message: message
        }));
        
        // Add immediate feedback to the log (will be replaced by the server response)
        addLogEntry('player-action', `💬 ${currentCharacter.name}: ${message}`);
        
        // Clear the input
        actionInput.value = '';
        
    } catch (error) {
        console.error('❌ Failed to send chat message:', error);
        addLogEntry('system', 'Failed to send chat message. Please try again.');
    }
}

async function rollDice(diceType) {
    if (!currentCampaign) {
        alert('Please select a campaign first.');
        return;
    }

    const modifierInput = document.getElementById('diceModifier');
    const advantageCheck = document.getElementById('advantageCheck');
    const disadvantageCheck = document.getElementById('disadvantageCheck');

    const modifier = parseInt(modifierInput?.value || '0') || 0;
    const advantage = advantageCheck?.checked || false;
    const disadvantage = disadvantageCheck?.checked || false;

    let advantageType = 'NORMAL';
    if (advantage && !disadvantage) advantageType = 'ADVANTAGE';
    else if (disadvantage && !advantage) advantageType = 'DISADVANTAGE';

    const diceNotation = modifier !== 0 ? `${diceType}${modifier >= 0 ? '+' : ''}${modifier}` : diceType;

    try {
        const response = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/dice/roll`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                dice: diceNotation,
                advantage_type: advantageType,
                reason: 'Quick roll'
            })
        });

        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const result = await response.json();

        // Send via WebSocket if connected
        if (websocket && websocket.readyState === WebSocket.OPEN) {
            websocket.send(JSON.stringify({
                type: 'dice_roll',
                dice: result.dice,
                results: result.results,
                total: result.total,
                reason: result.reason
            }));
        } else {
            // If not connected via WebSocket, add to log directly
            addLogEntry('dice-roll', `🎲 ${currentPlayer?.username || 'You'} rolled ${result.dice}: ${result.results.join(', ')} (Total: ${result.total}) - ${result.reason ? '- ' + result.reason : ''}`);
        }

    } catch (error) {
        console.error('Failed to roll dice:', error);
        addLogEntry('system', 'Failed to roll dice. Please try again.');
    }
}

async function triggerAIResponse() {
    const actionInput = document.getElementById('actionInput');
    let action = actionInput?.value?.trim();

    if (!action) {
        action = "What happens next in our adventure?";
    }

    if (!currentCampaign) {
        alert('Please select a campaign first.');
        return;
    }

    // No scene requirement! The AI can respond at campaign level
    console.log('🤖 Triggering AI response for campaign:', currentCampaign.id);

    try {
        addLogEntry('system', '🤖 Asking the DM: ' + action);
        
        const aiRequestBody = {
            action_description: action,
            target_players: null,
            private: false
        };
        
        console.log('🤖 Triggering AI response:', JSON.stringify(aiRequestBody, null, 2));
        
        const response = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/ai/action`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(aiRequestBody)
        });

        console.log('✅ AI response status:', response.status);
        
        if (!response.ok) {
            const errorText = await response.text();
            console.error('❌ AI response failed:', response.status, errorText);
            
            // Try to parse error details
            let errorDetail = errorText;
            try {
                const errorJson = JSON.parse(errorText);
                errorDetail = errorJson.detail || errorJson.message || errorText;
            } catch (e) {
                // Use raw text if not JSON
            }
            
            // Provide more specific error messages
            if (response.status === 400) {
                addLogEntry('system', '❌ DM request failed: Check that you have a character selected');
                addLogEntry('system', `💡 Error details: ${errorDetail}`);
            } else if (response.status === 404) {
                addLogEntry('system', '❌ DM request failed: Campaign not found');
                addLogEntry('system', '💡 Try refreshing the page and rejoining');
            } else if (response.status === 422) {
                addLogEntry('system', '❌ DM request failed: Data validation error');  
                addLogEntry('system', `💡 Error details: ${errorDetail}`);
            } else if (response.status === 500) {
                addLogEntry('system', '❌ DM response failed: AI engine error');
                addLogEntry('system', '💡 The AI engine may not be properly configured. Check the Settings page.');
                addLogEntry('system', '💡 Run `testAIHealth()` in console to diagnose AI issues');
            } else {
                addLogEntry('system', `❌ DM response failed (${response.status}): ${errorDetail}`);
            }
            return;
        }

        // Response should come via WebSocket, but let's also handle any direct response
        const result = await response.json();
        console.log('🎭 AI response result:', result);
        
        if (result && result.response) {
            addLogEntry('dm-narration', `🎭 DM: ${result.response}`);
        } else {
            // If no immediate response, let user know to wait for WebSocket
            addLogEntry('system', '⏳ DM is thinking... Response will appear shortly.');
        }

        // Clear the input
        if (actionInput) actionInput.value = '';

    } catch (error) {
        console.error('Failed to trigger AI response:', error);
        addLogEntry('system', '❌ Failed to get DM response: ' + error.message);
        addLogEntry('system', '💡 Try running `testAIHealth()` in console to check AI engine status');
    }
}

/* ==========================================================================
   Enhanced WebSocket Message Handling
   ========================================================================== */

// Handle WebSocket messages - ENHANCED
function handleWebSocketMessage(message) {
    console.log('Handling WebSocket message:', message);
    
    switch (message.type) {
        case 'chat':
            addLogEntry('player-action', `💬 ${message.character_name}: ${message.message}`, message.timestamp);
            break;
        case 'ai_response':
            addLogEntry('dm-narration', `🎭 DM: ${message.response}`, message.timestamp);
            break;
        case 'dice_roll':
            const playerName = message.player_id === currentPlayer?.player_id ? 'You' : message.player_id;
            addLogEntry('dice-roll', `🎲 ${playerName} rolled ${message.dice}: ${message.results.join(', ')} (Total: ${message.total}) ${message.reason ? '- ' + message.reason : ''}`, message.timestamp);
            break;
        case 'game_action':
            const actionPlayerName = message.player_id === currentPlayer?.player_id ? 'You' : message.player_id;
            addLogEntry('player-action', `⚔️ ${actionPlayerName}: ${message.action}`, message.timestamp);
            break;
        case 'player_connect':
            addLogEntry('system', `Player ${message.player_id} joined the game.`, message.timestamp);
            refreshPlayersList();
            break;
        case 'player_disconnect':
            addLogEntry('system', `Player ${message.player_id} left the game.`, message.timestamp);
            refreshPlayersList();
            break;
        case 'scene_created':
            addLogEntry('system', `New scene created: ${message.name}`, message.timestamp);
            currentScene = {
                id: message.scene_id,
                name: message.name,
                description: message.description,
                is_active: true
            };
            updateSceneInfo(currentScene);
            break;
        case 'game_state':
            updateGameState(message.data);
            break;
        case 'error':
            addLogEntry('system', `⚠️ Error: ${message.message}`, message.timestamp);
            break;
        case 'whisper':
            addLogEntry('system', `🤫 Whisper from ${message.from_player}: ${message.message}`, message.timestamp);
            break;
        case 'whisper_sent':
            addLogEntry('system', `🤫 Whisper sent to ${message.to_player}: ${message.message}`, message.timestamp);
            break;
        case 'vote_started':
            addLogEntry('system', `🗳️ Vote started: ${message.question}`, message.timestamp);
            break;
        case 'vote_update':
            addLogEntry('system', `🗳️ Vote updated for: ${message.vote_id}`, message.timestamp);
            break;
        case 'scene_ended':
            addLogEntry('system', `🎬 Scene ended`, message.timestamp);
            currentScene = null;
            break;
        default:
            console.log('Unknown message type:', message.type, message);
    }
}

/* ==========================================================================
   UI Helper Functions
   ========================================================================== */

function updateCharacterInfo() {
    const characterInfo = document.getElementById('characterInfo');
            if (characterInfo && currentCharacter) {
        characterInfo.innerHTML = `
            <h3>${currentCharacter.name}</h3>
            <div class="character-stats">
                <div class="stat-box">
                    <div class="label">Level</div>
                    <div class="value">${currentCharacter.level || 1}</div>
                </div>
                <div class="stat-box">
                    <div class="label">HP</div>
                    <div class="value">${currentCharacter.current_hp || 20}/${currentCharacter.max_hp || 20}</div>
                </div>
                <div class="stat-box">
                    <div class="label">AC</div>
                    <div class="value">${currentCharacter.armor_class || 15}</div>
                </div>
            </div>
        `;
    } else if (characterInfo) {
        characterInfo.innerHTML = `
            <h3>Select a Character</h3>
            <p>Create or select a character to begin playing.</p>
        `;
    }
}

async function refreshPlayersList() {
    const playersList = document.getElementById('playersList');
    if (playersList) {
        const playerName = currentPlayer ? currentPlayer.username : 'Demo Player';
        playersList.innerHTML = `
            <div class="player-item">
                <span class="status-indicator status-online"></span>
                <span>${playerName} (You)</span>
            </div>
        `;
    }
}

function clearInput() {
    const actionInput = document.getElementById('actionInput');
    if (actionInput) actionInput.value = '';
}

function updateGameState(data) {
    // Update game state based on received data
    console.log('Game state updated:', data);
}

/* ==========================================================================
   Modal Functions
   ========================================================================== */

function showCampaignModal() {
    const modal = document.getElementById('campaignModal');
    if (modal) {
        modal.style.display = 'block';
        loadCampaigns();
    }
}

function closeCampaignModal() {
    const modal = document.getElementById('campaignModal');
    if (modal) modal.style.display = 'none';
}

function showCharacterModal() {
    if (!currentCampaign) {
        alert('Please select a campaign first.');
        return;
    }
    const modal = document.getElementById('characterModal');
    if (modal) {
        modal.style.display = 'block';
        loadCharacters();
    }
}

function closeCharacterModal() {
    const modal = document.getElementById('characterModal');
    if (modal) modal.style.display = 'none';
}

function showCreateCampaignModal() {
    const modal = document.getElementById('createCampaignModal');
    if (modal) modal.style.display = 'block';
}

function closeCreateCampaignModal() {
    const modal = document.getElementById('createCampaignModal');
    if (modal) {
        modal.style.display = 'none';
        const form = document.getElementById('createCampaignForm');
        if (form) form.reset();
    }
}

function showCreateCharacterModal() {
    if (!currentCampaign) {
        alert('Please select a campaign first.');
        console.error('Cannot create character: no campaign selected');
        return;
    }
    const modal = document.getElementById('createCharacterModal');
    if (modal) {
        modal.style.display = 'block';
        
        // Initialize stats with sliders
        setStatMethod('pointbuy');
        updateStatCosts();
        
        // Add event listeners for sliders
        const stats = ['strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma'];
        stats.forEach(stat => {
            const slider = document.getElementById(stat);
            if (slider) {
                slider.addEventListener('input', updateStatCosts);
            }
        });
    }
}

function closeCreateCharacterModal() {
    const modal = document.getElementById('createCharacterModal');
    if (modal) {
        modal.style.display = 'none';
        const form = document.getElementById('createCharacterForm');
        if (form) form.reset();
        
        // Reset to default stats
        setStatMethod('pointbuy');
    }
}

function refreshCampaigns() {
    loadCampaigns();
}

function refreshCharacters() {
    if (!currentCampaign) {
        alert('Please select a campaign first.');
        return;
    }
    loadCharacters();
}

// Placeholder functions for buttons that don't have full implementation yet
function sendWhisper() {
    alert('Whisper functionality coming soon!');
}

function showInitiativeModal() {
    alert('Initiative rolling coming soon!');
}

function showSkillCheckModal() {
    alert('Skill check modal coming soon!');
}

/* ==========================================================================
   Global Functions (accessible from any page) - COMPLETE
   ========================================================================== */

// Export functions to global scope for use in other pages
if (typeof window !== 'undefined') {
    window.showCampaignModal = showCampaignModal;
    window.closeCampaignModal = closeCampaignModal;
    window.showCharacterModal = showCharacterModal;
    window.closeCharacterModal = closeCharacterModal;
    window.showCreateCampaignModal = showCreateCampaignModal;
    window.closeCreateCampaignModal = closeCreateCampaignModal;
    window.showCreateCharacterModal = showCreateCharacterModal;
    window.closeCreateCharacterModal = closeCreateCharacterModal;
    window.selectCampaign = selectCampaign;
    window.selectCharacter = selectCharacter;
    window.createCampaign = createCampaign;
    window.createCharacter = createCharacter;
    window.refreshCampaigns = refreshCampaigns;
    window.refreshCharacters = refreshCharacters;
    window.loadCampaigns = loadCampaigns;
    window.loadCharacters = loadCharacters;
    window.rollDice = rollDice;
    window.sendAction = sendAction;
    window.sendChat = sendChat;
    window.triggerAIResponse = triggerAIResponse;
    window.clearInput = clearInput;
    window.sendWhisper = sendWhisper;
    window.showInitiativeModal = showInitiativeModal;
    window.showSkillCheckModal = showSkillCheckModal;
    window.clearCurrentCampaign = clearCurrentCampaign;
    window.setStatMethod = setStatMethod;
    window.updateStatCosts = updateStatCosts;
    window.getAbilityModifier = getAbilityModifier;
    window.testWebSocketConnection = testWebSocketConnection;
    window.ensureActiveScene = ensureActiveScene;
}

/* ==========================================================================
   Debug Functions
   ========================================================================== */

// Add debug functions to help troubleshoot
function debugGameState() {
    console.log('🐛 DEBUG: Current Game State');
    console.log('Current Player:', currentPlayer);
    console.log('Current Campaign:', currentCampaign);
    console.log('Current Character:', currentCharacter);
    console.log('Current Scene:', currentScene);
    console.log('Auth Token:', authToken ? authToken.substring(0, 10) + '...' : 'none');
    console.log('WebSocket State:', websocket?.readyState);
    
    const actionInput = document.getElementById('actionInput');
    console.log('Action Input Element:', actionInput);
    console.log('Send Action Function:', typeof sendAction);
    console.log('Send Chat Function:', typeof sendChat);
}

// Test function for manual scene creation (add to debug functions section)
async function testSceneCreation() {
    if (!currentCampaign) {
        addLogEntry('system', '❌ No campaign selected for scene test');
        return;
    }
    
    addLogEntry('system', '🧪 Testing scene creation...');
    const scene = await ensureActiveScene();
    
    if (scene) {
        addLogEntry('system', `✅ Scene test successful! Scene ID: ${scene.id}`);
    } else {
        addLogEntry('system', '❌ Scene test failed');
    }
}

// Test AI health and functionality
async function testAIHealth() {
    try {
        addLogEntry('system', '🧪 Testing AI engine health...');
        
        const response = await fetch('/health');
        const health = await response.json();
        
        console.log('🔍 Full health response:', health);
        
        if (health.ai_engine) {
            const status = health.ai_engine.status;
            const backend = health.ai_engine.backend;
            const model = health.ai_engine.model;
            const configuredBackend = health.ai_engine.configured_backend;
            const configuredModel = health.ai_engine.configured_model;
            const error = health.ai_engine.error;
            
            addLogEntry('system', `🔍 AI Engine Status: ${status}`);
            addLogEntry('system', `🔍 Backend: ${backend || 'Not set'}`);
            addLogEntry('system', `🔍 Model: ${model || 'Not loaded'}`);
            addLogEntry('system', `🔍 Configured Backend: ${configuredBackend || 'Not configured'}`);
            addLogEntry('system', `🔍 Configured Model: ${configuredModel || 'Not configured'}`);
            
            if (error) {
                addLogEntry('system', `🚫 Error Details: ${error}`);
            }
            
            if (status === 'healthy') {
                addLogEntry('system', `✅ AI Engine is healthy!`);
                
                // Test a simple AI response
                if (currentCampaign) {
                    addLogEntry('system', '🤖 Testing AI response generation...');
                    const testResponse = await fetch(`${API_BASE}/campaigns/${currentCampaign.id}/ai/action`, {
                        method: 'POST',
                        headers: {
                            'Authorization': `Bearer ${authToken}`,
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({
                            action_description: 'Test message - please respond with a simple greeting as the DM',
                            private: false
                        })
                    });
                    
                    console.log('🔍 AI response test status:', testResponse.status);
                    
                    if (testResponse.ok) {
                        const testResult = await testResponse.json();
                        console.log('🔍 AI response test result:', testResult);
                        addLogEntry('system', '✅ AI response test successful! The DM should respond shortly.');
                        
                        if (testResult.response) {
                            addLogEntry('dm-narration', `🎭 DM (Test): ${testResult.response}`);
                        }
                    } else {
                        const errorText = await testResponse.text();
                        console.error('🔍 AI response test failed:', errorText);
                        addLogEntry('system', `❌ AI response test failed (${testResponse.status}): ${errorText}`);
                        
                        // Try to parse error details
                        try {
                            const errorData = JSON.parse(errorText);
                            if (errorData.detail) {
                                addLogEntry('system', `🔍 Error Detail: ${errorData.detail}`);
                            }
                        } catch (e) {
                            // Not JSON, just show raw error
                        }
                    }
                } else {
                    addLogEntry('system', '⚠️ No campaign selected - cannot test AI response generation');
                    addLogEntry('system', '💡 Select a campaign first, then run the test again');
                }
            } else {
                addLogEntry('system', `❌ AI Engine is unhealthy!`);
                
                // Provide helpful suggestions based on backend type
                if (configuredBackend === 'ollama') {
                    addLogEntry('system', '💡 Ollama Troubleshooting:');
                    addLogEntry('system', '   1. Check if Ollama is running: `ollama serve`');
                    addLogEntry('system', '   2. Check if model is available: `ollama list`');
                    addLogEntry('system', `   3. Pull model if missing: \`ollama pull ${configuredModel || 'llama2'}\``);
                    addLogEntry('system', '   4. Check Ollama logs for errors');
                    addLogEntry('system', '   5. Verify Ollama is accessible at http://localhost:11434');
                    
                    // Test Ollama directly
                    addLogEntry('system', '🔍 Testing Ollama connection directly...');
                    try {
                        const ollamaResponse = await fetch('http://localhost:11434/api/tags');
                        if (ollamaResponse.ok) {
                            const ollamaData = await ollamaResponse.json();
                            addLogEntry('system', `✅ Ollama is running! Available models: ${ollamaData.models?.map(m => m.name).join(', ') || 'None'}`);
                        } else {
                            addLogEntry('system', `❌ Ollama API error: ${ollamaResponse.status}`);
                        }
                    } catch (ollamaError) {
                        addLogEntry('system', `❌ Cannot reach Ollama: ${ollamaError.message}`);
                        addLogEntry('system', '💡 Make sure Ollama is installed and running');
                    }
                    
                } else if (configuredBackend === 'huggingface') {
                    addLogEntry('system', '💡 Hugging Face Troubleshooting:');
                    addLogEntry('system', '   1. Check if transformers is installed: `pip install transformers torch`');
                    addLogEntry('system', '   2. Verify model name is correct');
                    addLogEntry('system', '   3. Check if API token is valid (if using API)');
                    addLogEntry('system', '   4. Large models may take time to load on first request');
                    addLogEntry('system', '   5. Check available disk space for model downloads');
                } else {
                    addLogEntry('system', '💡 General Troubleshooting:');
                    addLogEntry('system', '   1. Check the Settings page to configure AI backend');
                    addLogEntry('system', '   2. Ensure all dependencies are installed');
                    addLogEntry('system', '   3. Check server logs for detailed error messages');
                }
            }
            
            if (health.ai_engine.available_models && health.ai_engine.available_models.length > 0) {
                addLogEntry('system', `📚 Available models: ${health.ai_engine.available_models.join(', ')}`);
            } else if (configuredBackend === 'ollama') {
                addLogEntry('system', '📚 No models found - run `ollama pull <model>` to download');
            }
            
        } else {
            addLogEntry('system', '❌ AI engine not found in health response');
            addLogEntry('system', '💡 The AI engine may not be initialized. Check server logs.');
            addLogEntry('system', '💡 Try restarting the server or check the configuration');
        }
        
        // Also show storage and general health
        if (health.storage) {
            addLogEntry('system', `💾 Storage: ${health.storage.status || 'unknown'}`);
        }
        
        addLogEntry('system', `🔗 Active connections: ${health.active_connections || 0}`);
        addLogEntry('system', `🕐 Server timestamp: ${health.timestamp}`);
        
    } catch (error) {
        console.error('🔍 Health check failed:', error);
        addLogEntry('system', `❌ Failed to check AI health: ${error.message}`);
        addLogEntry('system', '💡 Ensure the server is running and accessible');
        addLogEntry('system', '💡 Check browser console for detailed error information');
    }
}