"""
Storage Management System
Handles persistent data storage with JSON and SQLite backends
"""

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import aiosqlite
from datetime import datetime

logger = logging.getLogger(__name__)

class StorageBackend:
    """Abstract storage backend interface"""
    
    async def save(self, key: str, data: Any) -> bool:
        raise NotImplementedError
    
    async def load(self, key: str) -> Any:
        raise NotImplementedError
    
    async def delete(self, key: str) -> bool:
        raise NotImplementedError
    
    async def list_keys(self) -> List[str]:
        raise NotImplementedError
    
    async def initialize(self):
        pass
    
    async def close(self):
        pass
    
    async def health_check(self) -> Dict[str, Any]:
        return {"status": "healthy", "backend": "unknown"}

class JSONStorageBackend(StorageBackend):
    """JSON file-based storage backend"""
    
    def __init__(self, storage_path: str):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
    
    async def initialize(self):
        """Initialize JSON storage"""
        logger.info(f"Initializing JSON storage at {self.storage_path}")
    
    async def save(self, key: str, data: Any) -> bool:
        """Save data to JSON file"""
        async with self._lock:
            try:
                file_path = self.storage_path / f"{key}.json"
                
                # Create backup if file exists
                if file_path.exists():
                    backup_path = self.storage_path / f"{key}.json.backup"
                    file_path.rename(backup_path)
                
                # Write data
                with open(file_path, 'w') as f:
                    json.dump(data, f, indent=2, default=str)
                
                # Remove backup on success
                backup_path = self.storage_path / f"{key}.json.backup"
                if backup_path.exists():
                    backup_path.unlink()
                
                logger.debug(f"Saved data to {file_path}")
                return True
                
            except Exception as e:
                logger.error(f"Failed to save {key}: {e}")
                
                # Restore from backup if it exists
                backup_path = self.storage_path / f"{key}.json.backup"
                if backup_path.exists():
                    backup_path.rename(file_path)
                
                return False
    
    async def load(self, key: str) -> Any:
        """Load data from JSON file"""
        try:
            file_path = self.storage_path / f"{key}.json"
            
            if not file_path.exists():
                logger.debug(f"File not found: {file_path}")
                return None
            
            with open(file_path, 'r') as f:
                data = json.load(f)
            
            logger.debug(f"Loaded data from {file_path}")
            return data
            
        except Exception as e:
            logger.error(f"Failed to load {key}: {e}")
            return None
    
    async def delete(self, key: str) -> bool:
        """Delete JSON file"""
        try:
            file_path = self.storage_path / f"{key}.json"
            
            if file_path.exists():
                file_path.unlink()
                logger.debug(f"Deleted {file_path}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete {key}: {e}")
            return False
    
    async def list_keys(self) -> List[str]:
        """List all available keys"""
        try:
            keys = []
            for file_path in self.storage_path.glob("*.json"):
                if not file_path.name.endswith(".backup"):
                    keys.append(file_path.stem)
            return keys
            
        except Exception as e:
            logger.error(f"Failed to list keys: {e}")
            return []
    
    async def health_check(self) -> Dict[str, Any]:
        """Check JSON storage health"""
        return {
            "backend": "json",
            "status": "healthy" if self.storage_path.exists() else "unhealthy",
            "path": str(self.storage_path),
            "writable": os.access(self.storage_path, os.W_OK)
        }

class SQLiteStorageBackend(StorageBackend):
    """SQLite database storage backend"""
    
    def __init__(self, storage_path: str):
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = self.storage_path / "game_data.db"
        self._lock = asyncio.Lock()
    
    async def initialize(self):
        """Initialize SQLite database"""
        logger.info(f"Initializing SQLite storage at {self.db_path}")
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS game_data (
                    key TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await db.execute("""
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            
            await db.commit()
    
    async def save(self, key: str, data: Any) -> bool:
        """Save data to SQLite database"""
        async with self._lock:
            try:
                json_data = json.dumps(data, default=str)
                
                async with aiosqlite.connect(self.db_path) as db:
                    await db.execute("""
                        INSERT OR REPLACE INTO game_data (key, data, updated_at)
                        VALUES (?, ?, CURRENT_TIMESTAMP)
                    """, (key, json_data))
                    await db.commit()
                
                logger.debug(f"Saved data for key: {key}")
                return True
                
            except Exception as e:
                logger.error(f"Failed to save {key}: {e}")
                return False
    
    async def load(self, key: str) -> Any:
        """Load data from SQLite database"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "SELECT data FROM game_data WHERE key = ?", 
                    (key,)
                )
                row = await cursor.fetchone()
                
                if row:
                    data = json.loads(row[0])
                    logger.debug(f"Loaded data for key: {key}")
                    return data
                
                return None
                
        except Exception as e:
            logger.error(f"Failed to load {key}: {e}")
            return None
    
    async def delete(self, key: str) -> bool:
        """Delete data from SQLite database"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    "DELETE FROM game_data WHERE key = ?", 
                    (key,)
                )
                await db.commit()
                
                deleted = cursor.rowcount > 0
                if deleted:
                    logger.debug(f"Deleted data for key: {key}")
                
                return deleted
                
        except Exception as e:
            logger.error(f"Failed to delete {key}: {e}")
            return False
    
    async def list_keys(self) -> List[str]:
        """List all available keys"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("SELECT key FROM game_data")
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
                
        except Exception as e:
            logger.error(f"Failed to list keys: {e}")
            return []
    
    async def close(self):
        """Close SQLite connections"""
        # aiosqlite handles connection pooling automatically
        pass
    
    async def health_check(self) -> Dict[str, Any]:
        """Check SQLite storage health"""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("SELECT 1")
            
            return {
                "backend": "sqlite",
                "status": "healthy",
                "path": str(self.db_path),
                "size_mb": round(self.db_path.stat().st_size / 1024 / 1024, 2)
            }
            
        except Exception as e:
            return {
                "backend": "sqlite",
                "status": "unhealthy",
                "error": str(e)
            }

class StorageManager:
    """Main storage manager that handles different backends"""
    
    def __init__(self, storage_path: str, backend_type: str = "json"):
        self.storage_path = storage_path
        self.backend_type = backend_type
        
        if backend_type.lower() == "sqlite":
            self.backend = SQLiteStorageBackend(storage_path)
        else:
            self.backend = JSONStorageBackend(storage_path)
    
    async def initialize(self):
        """Initialize storage backend"""
        await self.backend.initialize()
        logger.info(f"Storage manager initialized with {self.backend_type} backend")
    
    async def save(self, key: str, data: Any) -> bool:
        """Save data"""
        return await self.backend.save(key, data)
    
    async def load(self, key: str) -> Any:
        """Load data"""
        return await self.backend.load(key)
    
    async def delete(self, key: str) -> bool:
        """Delete data"""
        return await self.backend.delete(key)
    
    async def list_keys(self) -> List[str]:
        """List all keys"""
        return await self.backend.list_keys()
    
    async def create_snapshot(self, snapshot_name: str) -> bool:
        """Create a snapshot of all data"""
        try:
            all_keys = await self.list_keys()
            snapshot_data = {}
            
            for key in all_keys:
                data = await self.load(key)
                if data is not None:
                    snapshot_data[key] = data
            
            snapshot_key = f"snapshot_{snapshot_name}_{datetime.utcnow().isoformat()}"
            return await self.save(snapshot_key, {
                "snapshot_name": snapshot_name,
                "created_at": datetime.utcnow().isoformat(),
                "data": snapshot_data
            })
            
        except Exception as e:
            logger.error(f"Failed to create snapshot {snapshot_name}: {e}")
            return False
    
    async def restore_snapshot(self, snapshot_key: str) -> bool:
        """Restore from a snapshot"""
        try:
            snapshot_data = await self.load(snapshot_key)
            if not snapshot_data or "data" not in snapshot_data:
                return False
            
            for key, data in snapshot_data["data"].items():
                await self.save(key, data)
            
            logger.info(f"Restored from snapshot: {snapshot_key}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to restore snapshot {snapshot_key}: {e}")
            return False
    
    async def close(self):
        """Close storage backend"""
        await self.backend.close()
    
    async def health_check(self) -> Dict[str, Any]:
        """Check storage health"""
        return await self.backend.health_check()