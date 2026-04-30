"""
Модуль lobby.py
===============
Управление игровыми комнатами (lobby) для multiplayer режима.
"""

from __future__ import annotations

import uuid
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Set

from .cards import DeckType
from .game_state import GameState
from .player import AIPlayer, HumanPlayer, Player


class RoomStatus(Enum):
    """Статус игровой комнаты."""
    WAITING = "waiting"      # Ожидание игроков
    READY = "ready"          # Достаточно игроков, можно начинать
    PLAYING = "playing"      # Игра идёт
    FINISHED = "finished"    # Игра завершена


@dataclass
class RoomPlayer:
    """Игрок в комнате."""
    socket_id: str
    name: str
    is_creator: bool = False
    is_ready: bool = False
    connected: bool = True
    player_index: int = -1  # Индекс в GameState (-1 пока не назначен)


@dataclass
class GameRoom:
    """
    Игровая комната.
    
    Attributes:
        id: Уникальный идентификатор комнаты
        name: Название комнаты
        creator_id: Socket ID создателя
        status: Текущий статус
        deck_type: Тип колоды
        max_players: Максимальное количество игроков
        max_human_players: Максимальное количество реальных игроков
        players: Список игроков в комнате (socket_id -> RoomPlayer)
        game_state: Объект игры (None до начала)
        created_at: Время создания
    """
    id: str
    name: str
    creator_id: str
    status: RoomStatus = RoomStatus.WAITING
    deck_type: DeckType = DeckType.DECK_24
    max_players: int = 4
    max_human_players: int = 4
    players: Dict[str, RoomPlayer] = field(default_factory=dict)
    game_state: Optional[GameState] = None
    created_at: float = field(default_factory=time.time)
    trumps_on_right: bool = False
    
    def to_dict(self, include_game_state: bool = False) -> dict:
        """Преобразует комнату в словарь для JSON."""
        return {
            'id': self.id,
            'name': self.name,
            'creator_id': self.creator_id,
            'status': self.status.value,
            'deck_type': self.deck_type.value,
            'max_players': self.max_players,
            'max_human_players': self.max_human_players,
            'current_players': len(self.players),
            'players': [
                {
                    'socket_id': p.socket_id,
                    'name': p.name,
                    'is_creator': p.is_creator,
                    'is_ready': p.is_ready,
                    'connected': p.connected,
                    'player_index': p.player_index
                }
                for p in self.players.values()
            ],
            'can_start': self.can_start(),
            'created_at': self.created_at
        }
    
    def can_start(self) -> bool:
        """Проверяет, можно ли начать игру."""
        if self.status not in [RoomStatus.WAITING, RoomStatus.READY]:
            return False
        
        human_count = len([p for p in self.players.values() if p.connected])
        return 1 <= human_count <= self.max_human_players
    
    def add_player(self, socket_id: str, name: str, is_creator: bool = False) -> RoomPlayer:
        """Добавляет игрока в комнату."""
        # Генерируем уникальное имя если нужно
        base_name = name
        counter = 1
        existing_names = {p.name for p in self.players.values()}
        while name in existing_names:
            name = f"{base_name}_{counter}"
            counter += 1
        
        player = RoomPlayer(
            socket_id=socket_id,
            name=name,
            is_creator=is_creator,
            is_ready=False,
            player_index=-1
        )
        self.players[socket_id] = player
        
        # Автоматически готовим создателя
        if is_creator:
            player.is_ready = True
        
        self._update_status()
        return player
    
    def remove_player(self, socket_id: str) -> Optional[RoomPlayer]:
        """Удаляет игрока из комнаты."""
        if socket_id in self.players:
            player = self.players.pop(socket_id)
            
            # Если ушёл создатель и игра не началась - комната закрывается
            if player.is_creator and self.status == RoomStatus.WAITING:
                return None  # Сигнал закрытия комнаты
            
            self._update_status()
            return player
        return None
    
    def set_player_ready(self, socket_id: str, ready: bool = True) -> bool:
        """Устанавливает статус готовности игрока."""
        if socket_id in self.players:
            self.players[socket_id].is_ready = ready
            self._update_status()
            return True
        return False
    
    def _update_status(self):
        """Обновляет статус комнаты."""
        if self.status == RoomStatus.WAITING:
            ready_count = sum(1 for p in self.players.values() if p.is_ready and p.connected)
            if ready_count >= 1:
                self.status = RoomStatus.READY
    
    def start_game(self) -> Optional[GameState]:
        """
        Начинает игру.
        
        Returns:
            GameState если игра началась успешно, None если нельзя начать
        """
        import sys
        print(f"[LOBBY DEBUG] start_game called")
        
        if not self.can_start():
            print(f"[LOBBY DEBUG] Cannot start game, can_start() returned False")
            return None
        
        # Определяем количество игроков
        human_players_list = [p for p in self.players.values() if p.connected]
        num_bots = self.max_players - len(human_players_list)
        
        print(f"[LOBBY DEBUG] Human players: {[p.name for p in human_players_list]}")
        print(f"[LOBBY DEBUG] Num bots: {num_bots}")
        
        # Создаём имена игроков
        player_names = []
        
        for i, rp in enumerate(human_players_list):
            player_names.append(rp.name)
            rp.player_index = i
        
        # Добавляем ботов
        for i in range(num_bots):
            player_names.append(f"Бот {i+1}")
        
        print(f"[LOBBY DEBUG] Player names: {player_names}")
        
        # Создаём игру - все AI изначально
        self.game_state = GameState(
            player_names,
            human_player_index=-1,  # Все AI изначально
            deck_type=self.deck_type,
            trumps_on_right=self.trumps_on_right
        )
        
        print(f"[LOBBY DEBUG] GameState created with players: {[p.name for p in self.game_state.players]}")
        
        # Теперь заменяем AI на Human для реальных игроков
        from .player import HumanPlayer
        
        for rp in human_players_list:
            idx = rp.player_index
            print(f"[LOBBY DEBUG] Processing human player {rp.name} at index {idx}")
            if idx >= 0 and idx < len(self.game_state.players):
                old_player = self.game_state.players[idx]
                print(f"[LOBBY DEBUG] Replacing {old_player.name} with HumanPlayer")
                # Создаём HumanPlayer с тем же именем и картами
                new_player = HumanPlayer(old_player.name)
                new_player.hand = old_player.hand
                new_player.is_out = old_player.is_out
                new_player.trumps_on_right = old_player.trumps_on_right
                self.game_state.players[idx] = new_player
                print(f"[LOBBY DEBUG] New player hand: {len(new_player.hand)} cards")
                
                # Обновляем attacker/defender ссылки если нужно
                if self.game_state.attacker == old_player:
                    self.game_state.attacker = new_player
                    print(f"[LOBBY DEBUG] Updated attacker reference")
                if self.game_state.defender == old_player:
                    self.game_state.defender = new_player
                    print(f"[LOBBY DEBUG] Updated defender reference")
        
        print(f"[LOBBY DEBUG] Final players: {[p.name for p in self.game_state.players]}")
        sys.stdout.flush()
        
        self.status = RoomStatus.PLAYING
        return self.game_state
    
    def get_player_by_index(self, index: int) -> Optional[RoomPlayer]:
        """Находит игрока комнаты по индексу в GameState."""
        for p in self.players.values():
            if p.player_index == index:
                return p
        return None
    
    def is_player_turn(self, socket_id: str) -> bool:
        """Проверяет, является ли игрок текущим активным игроком."""
        if not self.game_state or self.status != RoomStatus.PLAYING:
            return False
        
        player = self.players.get(socket_id)
        if not player or player.player_index < 0:
            return False
        
        game_player = self.game_state.players[player.player_index]
        
        # Проверяем разные фазы
        phase = self.game_state.current_phase
        
        if phase.value in ['waiting_for_attack', 'attack_in_progress']:
            return game_player == self.game_state.attacker
        elif phase.value == 'transfer_possible':
            return game_player == self.game_state.defender
        elif phase.value == 'beating_phase':
            return game_player == self.game_state.defender
        elif phase.value == 'adding_phase':
            # В фазе подкидывания любой не-защитник может быть активным
            if game_player == self.game_state.defender:
                return False
            # Проверяем, есть ли у него решение
            if hasattr(self.game_state, '_players_add_decision'):
                decision = self.game_state._players_add_decision.get(game_player.name)
                return decision is None  # Ещё не решил
            return True
        
        return False


class RoomManager:
    """
    Менеджер игровых комнат.
    
    Управляет созданием, удалением и поиском комнат.
    """
    
    def __init__(self):
        self.rooms: Dict[str, GameRoom] = {}
        self.socket_to_room: Dict[str, str] = {}  # socket_id -> room_id
    
    def create_room(self, creator_socket_id: str, name: str, 
                    deck_type: DeckType = DeckType.DECK_24,
                    max_players: int = 4,
                    max_human_players: int = 4,
                    creator_name: str = "Игрок",
                    trumps_on_right: bool = False) -> GameRoom:
        """
        Создаёт новую комнату.
        
        Args:
            creator_socket_id: Socket ID создателя
            name: Название комнаты
            deck_type: Тип колоды
            max_players: Максимальное количество игроков всего
            max_human_players: Максимальное количество реальных игроков
            creator_name: Имя создателя комнаты
            trumps_on_right: Козыри справа (True) или слева (False)
            
        Returns:
            Созданная комната
        """
        room_id = str(uuid.uuid4())[:8]  # Короткий ID
        
        room = GameRoom(
            id=room_id,
            name=name or f"Комната {room_id}",
            creator_id=creator_socket_id,
            deck_type=deck_type,
            max_players=max_players,
            max_human_players=max_human_players,
            trumps_on_right=trumps_on_right
        )
        
        # Добавляем создателя как игрока с его именем
        room.add_player(creator_socket_id, creator_name, is_creator=True)
        
        self.rooms[room_id] = room
        self.socket_to_room[creator_socket_id] = room_id
        
        return room
    
    def join_room(self, room_id: str, socket_id: str, player_name: str) -> Optional[GameRoom]:
        """
        Добавляет игрока в комнату.
        
        Args:
            room_id: ID комнаты
            socket_id: Socket ID игрока
            player_name: Имя игрока
            
        Returns:
            Комната если успешно, None если нельзя присоединиться
        """
        room = self.rooms.get(room_id)
        if not room:
            return None
        
        if room.status != RoomStatus.WAITING:
            return None
        
        if len(room.players) >= room.max_human_players:
            return None
        
        # Удаляем из предыдущей комнаты если был
        self.leave_room(socket_id)
        
        # Добавляем в новую
        room.add_player(socket_id, player_name)
        self.socket_to_room[socket_id] = room_id
        
        return room
    
    def leave_room(self, socket_id: str) -> Optional[GameRoom]:
        """
        Удаляет игрока из комнаты.
        
        Args:
            socket_id: Socket ID игрока
            
        Returns:
            Комната если игрок был удалён, None если игрока не было в комнате
        """
        room_id = self.socket_to_room.get(socket_id)
        if not room_id:
            return None
        
        room = self.rooms.get(room_id)
        if not room:
            return None
        
        # Удаляем игрока
        result = room.remove_player(socket_id)
        
        # Если комната закрыта (создатель ушёл) или пуста
        if result is None or len(room.players) == 0:
            del self.rooms[room_id]
        
        # Удаляем из маппинга
        if socket_id in self.socket_to_room:
            del self.socket_to_room[socket_id]
        
        return room
    
    def get_room_by_socket(self, socket_id: str) -> Optional[GameRoom]:
        """Находит комнату по socket ID игрока."""
        room_id = self.socket_to_room.get(socket_id)
        if room_id:
            return self.rooms.get(room_id)
        return None
    
    def get_room(self, room_id: str) -> Optional[GameRoom]:
        """Находит комнату по ID."""
        return self.rooms.get(room_id)
    
    def list_rooms(self) -> List[dict]:
        """Возвращает список доступных комнат."""
        return [
            room.to_dict() 
            for room in self.rooms.values() 
            if room.status in [RoomStatus.WAITING, RoomStatus.READY]
        ]
    
    def cleanup_inactive(self, max_age_seconds: float = 3600):
        """Удаляет неактивные комнаты."""
        current_time = time.time()
        to_remove = []
        
        for room_id, room in self.rooms.items():
            # Удаляем комнаты старше max_age_seconds
            if current_time - room.created_at > max_age_seconds:
                to_remove.append(room_id)
                continue
            
            # Удаляем отключённых игроков из активных комнат
            if room.status == RoomStatus.PLAYING:
                disconnected = [
                    sid for sid, p in room.players.items() 
                    if not p.connected and time.time() - room.created_at > 300  # 5 минут
                ]
                for sid in disconnected:
                    room.remove_player(sid)
                    if sid in self.socket_to_room:
                        del self.socket_to_room[sid]
        
        for room_id in to_remove:
            room = self.rooms.pop(room_id, None)
            if room:
                for sid in list(room.players.keys()):
                    if sid in self.socket_to_room:
                        del self.socket_to_room[sid]


# Глобальный экземпляр менеджера
room_manager = RoomManager()