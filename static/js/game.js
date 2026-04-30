/**
 * Переводной Дурак - Multiplayer
 * Основной JavaScript файл игры
 */

// ==================== ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ====================

let socket = null;
let currentScreen = 'main-menu';
let currentRoom = null;
let mySocketId = null;
let myPlayerName = '';
let gameState = null;
let selectedCards = new Set(); // Выбранные карты (индексы)
let selectedAttackCard = null; // Выбранная атакующая карта (индля защиты)

// ==================== ИНИЦИАЛИЗАЦИЯ ====================

document.addEventListener('DOMContentLoaded', () => {
    initSocket();
    updateSinglePlayerOptions();
    updateMultiPlayerOptions();
    
    // Загружаем список комнат при входе в меню лобби
    document.getElementById('lobby-menu').addEventListener('show', loadAvailableRooms);
});

// ==================== SOCKET.IO ====================

function initSocket() {
    socket = io();
    
    socket.on('connect', () => {
        console.log('Connected to server, socket ID:', socket.id);
        mySocketId = socket.id;
        showToast('Подключено к серверу');
    });
    
    socket.on('disconnect', () => {
        console.log('Disconnected from server');
        showToast('Отключено от сервера', 'error');
    });
    
    socket.on('connected', (data) => {
        mySocketId = data.socket_id;
    });
    
    // Лобби события
    socket.on('room_created', (data) => {
        currentRoom = data.room;
        mySocketId = data.your_socket_id;
        updateLobbyUI();
        showScreen('room-lobby');
        showToast('Комната создана!');
    });
    
    socket.on('joined_room', (data) => {
        currentRoom = data.room;
        mySocketId = data.your_socket_id;
        updateLobbyUI();
        showScreen('room-lobby');
        showToast('Вы присоединились к комнате');
    });
    
    socket.on('player_joined', (data) => {
        currentRoom = data.room;
        updateLobbyUI();
    });
    
    socket.on('player_left', (data) => {
        currentRoom = data.room;
        updateLobbyUI();
    });
    
    socket.on('player_ready_changed', (data) => {
        currentRoom = data.room;
        updateLobbyUI();
    });
    
    socket.on('game_started', (data) => {
        currentRoom = data.room;
        gameState = data.state;
        console.log('Game started, state:', gameState);
        showScreen('game-screen');
        updateGameUI();
    });
    
    socket.on('game_state', (state) => {
        gameState = state;
        console.log('Game state update:', gameState);
        updateGameUI();
    });
    
    socket.on('action_success', (data) => {
        showToast(data.message);
        selectedCards.clear();
        selectedAttackCard = null;
    });
    
    socket.on('action_error', (data) => {
        showToast(data.message, 'error');
        selectedCards.clear();
        selectedAttackCard = null;
        updateGameUI();
    });
    
    socket.on('error', (data) => {
        showToast(data.message, 'error');
        console.error('Socket error:', data.message);
    });
    
    // Одиночная игра
    socket.on('single_state', (state) => {
        gameState = state;
        updateSingleGameUI();
    });
    
    socket.on('single_game_over', (data) => {
        showGameOver(data.loser);
    });
}

// ==================== НАВИГАЦИЯ ====================

function showScreen(screenId) {
    // Скрываем все экраны
    document.querySelectorAll('.screen').forEach(screen => {
        screen.classList.remove('active');
    });
    
    // Показываем нужный
    const target = document.getElementById(screenId);
    if (target) {
        target.classList.add('active');
        currentScreen = screenId;
        
        // Триггер события show для дополнительной логики
        const event = new CustomEvent('show');
        target.dispatchEvent(event);
    }
}

// ==================== ОДИНОЧНАЯ ИГРА ====================

function updateSinglePlayerOptions() {
    const deckType = parseInt(document.getElementById('single-deck-select').value);
    const playersSelect = document.getElementById('single-players-select');
    
    // Определяем максимум игроков
    const maxPlayers = deckType === 24 ? 4 : 6;
    
    // Сохраняем текущий выбор
    const currentValue = playersSelect.value;
    
    // Очищаем и заполняем заново
    playersSelect.innerHTML = '';
    for (let i = 2; i <= maxPlayers; i++) {
        const option = document.createElement('option');
        option.value = i;
        option.textContent = i;
        playersSelect.appendChild(option);
    }
    
    // Восстанавливаем выбор если возможно
    if (currentValue <= maxPlayers) {
        playersSelect.value = currentValue;
    }
}

async function startSingleGame() {
    const deckType = parseInt(document.getElementById('single-deck-select').value);
    const numPlayers = parseInt(document.getElementById('single-players-select').value);
    const trumpsOnRight = document.getElementById('single-trumps-right').checked;
    
    try {
        const response = await fetch('/api/single/new_game', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ 
                deck_type: deckType, 
                num_players: numPlayers,
                trumps_on_right: trumpsOnRight
            })
        });
        
        const data = await response.json();
        if (data.status === 'ok') {
            showScreen('game-screen');
            document.getElementById('player-hand-section').style.display = 'none'; // Скрываем руку для наблюдателя
            document.getElementById('action-panel').style.display = 'none'; // Скрываем панель действий
            
            // Запускаем авто-игру
            socket.emit('get_single_state');
            await fetch('/api/single/auto', { method: 'POST' });
        }
    } catch (error) {
        console.error('Error starting single game:', error);
        showToast('Ошибка запуска игры', 'error');
    }
}

function updateSingleGameUI() {
    if (!gameState) return;
    
    updateGameHeader();
    updatePlayersTable();
    updateTable();
}

// ==================== МУЛЬТИПЛЕЕР - ЛОББИ ====================

function updateMultiPlayerOptions() {
    const deckType = parseInt(document.getElementById('multi-deck-select').value);
    const totalSelect = document.getElementById('multi-total-players');
    const humanSelect = document.getElementById('multi-human-players');
    
    const maxPlayers = deckType === 24 ? 4 : 6;
    
    // Обновляем общее количество
    const currentTotal = totalSelect.value;
    totalSelect.innerHTML = '';
    for (let i = 2; i <= maxPlayers; i++) {
        const option = document.createElement('option');
        option.value = i;
        option.textContent = i;
        totalSelect.appendChild(option);
    }
    if (currentTotal <= maxPlayers) {
        totalSelect.value = currentTotal;
    }
    
    // Обновляем максимум человек (начинаем с 1 для игры с ботами)
    const currentHuman = humanSelect.value;
    humanSelect.innerHTML = '';
    for (let i = 1; i <= maxPlayers; i++) {
        const option = document.createElement('option');
        option.value = i;
        option.textContent = i;
        humanSelect.appendChild(option);
    }
    if (currentHuman <= maxPlayers) {
        humanSelect.value = Math.min(currentHuman, currentTotal);
    }
}

async function loadAvailableRooms() {
    try {
        const response = await fetch('/api/rooms');
        const rooms = await response.json();
        
        const container = document.getElementById('available-rooms');
        
        if (rooms.length === 0) {
            container.innerHTML = '<div class="no-rooms">Нет доступных комнат</div>';
            return;
        }
        
        container.innerHTML = rooms.map(room => `
            <div class="room-item" onclick="joinRoomById('${room.id}')">
                <div class="room-item-name">${escapeHtml(room.name)}</div>
                <div class="room-item-info">
                    <span class="room-item-players">👥 ${room.current_players}/${room.max_human_players}</span>
                    <span class="room-item-deck">🎴 ${room.deck_type} карт</span>
                    <span class="room-item-status ${room.status}">${getStatusText(room.status)}</span>
                </div>
            </div>
        `).join('');
        
    } catch (error) {
        console.error('Error loading rooms:', error);
        document.getElementById('available-rooms').innerHTML = 
            '<div class="error">Ошибка загрузки</div>';
    }
}

function getStatusText(status) {
    const statuses = {
        'waiting': 'Ожидание',
        'ready': 'Готова к старту',
        'playing': 'Играет'
    };
    return statuses[status] || status;
}

function createRoom() {
    const name = document.getElementById('room-name').value.trim() || 'Комната';
    const deckType = parseInt(document.getElementById('multi-deck-select').value);
    const maxPlayers = parseInt(document.getElementById('multi-total-players').value);
    const maxHumanPlayers = parseInt(document.getElementById('multi-human-players').value);
    const playerName = document.getElementById('creator-name').value.trim() || 'Игрок';
    const trumpsOnRight = document.getElementById('room-trumps-right').checked;
    
    myPlayerName = playerName;
    
    socket.emit('create_room', {
        name: name,
        deck_type: deckType,
        max_players: maxPlayers,
        max_human_players: maxHumanPlayers,
        player_name: playerName,
        trumps_on_right: trumpsOnRight
    });
}

function joinRoom() {
    const roomId = document.getElementById('join-room-id').value.trim();
    const playerName = document.getElementById('join-player-name').value.trim() || 'Игрок';
    
    if (!roomId) {
        showToast('Введите ID комнаты', 'error');
        return;
    }
    
    myPlayerName = playerName;
    
    socket.emit('join_room', {
        room_id: roomId,
        player_name: playerName
    });
}

function joinRoomById(roomId) {
    document.getElementById('join-room-id').value = roomId;
    showScreen('join-room');
}

function leaveRoom() {
    socket.emit('leave_room', {});
    currentRoom = null;
    showScreen('lobby-menu');
    loadAvailableRooms();
}

function updateLobbyUI() {
    if (!currentRoom) return;
    
    document.getElementById('lobby-room-name').textContent = currentRoom.name;
    document.getElementById('lobby-room-id').textContent = currentRoom.id;
    document.getElementById('players-count').textContent = 
        `(${currentRoom.current_players}/${currentRoom.max_human_players})`;
    
    // Список игроков
    const playersList = document.getElementById('lobby-players-list');
    playersList.innerHTML = currentRoom.players.map(p => `
        <div class="player-item ${p.socket_id === mySocketId ? 'is-me' : ''}">
            <span class="player-name">${escapeHtml(p.name)}</span>
            ${p.is_creator ? '<span class="badge creator">👑 Создатель</span>' : ''}
            ${p.is_ready ? '<span class="badge ready">✓ Готов</span>' : ''}
            ${p.socket_id === mySocketId ? '<span class="badge me">Вы</span>' : ''}
        </div>
    `).join('');
    
    // Настройки
    document.getElementById('lobby-deck-type').textContent = `${currentRoom.deck_type} карт`;
    document.getElementById('lobby-total-players').textContent = currentRoom.max_players;
    document.getElementById('lobby-status').textContent = getStatusText(currentRoom.status);
    document.getElementById('lobby-status').className = `value status-${currentRoom.status}`;
    
    // Кнопка старта (только для создателя)
    const startBtn = document.getElementById('btn-start-game');
    const isCreator = currentRoom.players.find(p => p.socket_id === mySocketId)?.is_creator || false;
    
    startBtn.disabled = !isCreator || !currentRoom.can_start;
    startBtn.style.display = isCreator ? 'inline-block' : 'none';
}

function copyRoomId() {
    if (currentRoom) {
        navigator.clipboard.writeText(currentRoom.id).then(() => {
            showToast('ID скопирован в буфер обмена');
        });
    }
}

function startMultiplayerGame() {
    socket.emit('start_game', {});
}

// ==================== ИГРОВОЙ ИНТЕРФЕЙС ====================

function updateGameUI() {
    if (!gameState) return;
    
    updateGameHeader();
    updatePlayersTable();
    updateTable();
    updatePlayerHand();
    updateActionPanel();
    
    // Проверяем окончание игры
    if (gameState.is_game_over) {
        const loser = gameState.players.find(p => !p.is_out);
        showGameOver(loser?.name || 'Неизвестно');
    }
}

function updateGameHeader() {
    document.getElementById('game-phase').textContent = gameState.phase_name;
    document.getElementById('game-phase').className = `phase-badge ${gameState.phase}`;
    
    if (gameState.trump) {
        const trumpEl = document.getElementById('game-trump');
        trumpEl.innerHTML = `Козырь: <span class="trump-suit ${gameState.trump.color}">${gameState.trump.symbol}</span>`;
    }
    
    document.getElementById('game-deck-count').textContent = gameState.deck_remaining;
}

function updatePlayersTable() {
    if (!gameState || !gameState.players) return;
    
    const numPlayers = gameState.players.length;
    const positions = getSeatingPositions(numPlayers);
    
    // Скрываем все позиции
    for (let i = 0; i < 6; i++) {
        const pos = document.getElementById(`player-pos-${i}`);
        if (pos) {
            pos.style.display = 'none';
            pos.className = 'player-position';
        }
    }
    
    // Находим свой индекс
    const myIndex = gameState.players.findIndex(p => p.name === gameState.for_player);
    const isObserver = myIndex === -1;
    
    // Отображаем игроков
    gameState.players.forEach((player, index) => {
        let posIndex;
        if (isObserver) {
            // Для наблюдателя просто по порядку
            posIndex = index < positions.length ? index : -1;
        } else {
            // Для игрока - относительно себя (внизу)
            const offset = (index - myIndex + numPlayers) % numPlayers;
            posIndex = offset < positions.length ? offset : -1;
        }
        
        if (posIndex === -1 || posIndex >= positions.length) return;
        
        const posEl = document.getElementById(`player-pos-${posIndex}`);
        if (!posEl) return;
        
        posEl.style.display = 'flex';
        posEl.className = `player-position ${positions[posIndex]}`;
        
        // Информация об игроке
        const nameEl = posEl.querySelector('.player-name');
        const cardsEl = posEl.querySelector('.player-cards');
        const roleEl = posEl.querySelector('.player-role');
        
        nameEl.textContent = player.name + (player.name === gameState.for_player ? ' (Вы)' : '');
        cardsEl.textContent = player.is_out ? 'ВЫШЕЛ' : `${player.card_count} карт`;
        
        // Роль
        roleEl.textContent = '';
        posEl.classList.remove('attacker', 'defender', 'out');
        
        if (player.is_out) {
            roleEl.textContent = '✓';
            posEl.classList.add('out');
        } else if (player.is_attacker) {
            roleEl.textContent = '⚔️';
            posEl.classList.add('attacker');
        } else if (player.is_defender) {
            roleEl.textContent = '🛡️';
            posEl.classList.add('defender');
        }
        
        // Показываем карты если вышел
        if (player.is_out && player.hand) {
            const avatarEl = posEl.querySelector('.player-avatar');
            avatarEl.innerHTML = player.hand.slice(0, 3).map(c => 
                `<div class="mini-card ${c.color}">${c.rank_name}${c.suit_symbol}</div>`
            ).join('');
        }
    });
}

function getSeatingPositions(numPlayers) {
    const configs = {
        2: ['bottom', 'top'],
        3: ['bottom', 'left', 'right'],
        4: ['bottom', 'left', 'top', 'right'],
        5: ['bottom', 'left', 'top-left', 'top-right', 'right'],
        6: ['bottom', 'bottom-left', 'left', 'top', 'right', 'bottom-right']
    };
    return configs[numPlayers] || configs[4];
}

function updateTable() {
    const tableEl = document.getElementById('table-cards');
    const transferEl = document.getElementById('transfer-chain');
    const ranksEl = document.getElementById('available-ranks');
    
    // Цепочка переводов
    if (gameState.transfer_chain && gameState.transfer_chain.length > 0) {
        transferEl.innerHTML = 'Перевод: ' + gameState.transfer_chain.join(' → ');
        transferEl.style.display = 'block';
    } else {
        transferEl.style.display = 'none';
    }
    
    // Карты на столе
    if ((gameState.attacking_cards.length === 0 && gameState.beaten_pairs.length === 0)) {
        tableEl.innerHTML = '<div class="empty-table-message">Стол пуст</div>';
    } else {
        tableEl.innerHTML = '';
        
        // Отбитые пары
        gameState.beaten_pairs.forEach(pair => {
            const pairEl = document.createElement('div');
            pairEl.className = 'card-pair beaten';
            pairEl.innerHTML = `
                ${createCardHTML(pair.attack)}
                ${createCardHTML(pair.cover)}
            `;
            tableEl.appendChild(pairEl);
        });
        
        // Атакующие карты
        gameState.attacking_cards.forEach((card, idx) => {
            const pairEl = document.createElement('div');
            const isSelected = selectedAttackCard === idx;
            pairEl.className = `card-pair attacking ${isSelected ? 'selected' : ''}`;
            pairEl.onclick = () => selectAttackCard(idx);
            pairEl.innerHTML = `
                ${createCardHTML(card)}
                <div class="card-slot empty">?</div>
            `;
            tableEl.appendChild(pairEl);
        });
    }
    
    // Доступные ранги
    if (gameState.available_ranks && gameState.available_ranks.length > 0) {
        ranksEl.innerHTML = 'Подкидывание: ' + 
            gameState.available_ranks.map(r => `<span class="rank-badge">${r}</span>`).join(' ');
        ranksEl.style.display = 'block';
    } else {
        ranksEl.style.display = 'none';
    }
}

function createCardHTML(card) {
    return `
        <div class="card ${card.color} ${card.is_trump ? 'trump' : ''}">
            <div class="card-rank">${card.rank_name}</div>
            <div class="card-suit">${card.suit_symbol}</div>
            ${card.is_trump ? '<div class="trump-marker">★</div>' : ''}
        </div>
    `;
}

function updatePlayerHand() {
    const handEl = document.getElementById('player-hand');
    const handSection = document.getElementById('player-hand-section');
    
    if (!gameState || !gameState.for_player) {
        handSection.style.display = 'none';
        return;
    }
    
    handSection.style.display = 'block';
    
    const myPlayer = gameState.players.find(p => p.name === gameState.for_player);
    
    if (!myPlayer || !myPlayer.hand) {
        handEl.innerHTML = '<div class="no-cards">Нет карт</div>';
        return;
    }
    
    // Используем порядок карт как есть - он уже отсортирован на сервере
    // (козыри слева). Индексы в UI соответствуют индексам в myPlayer.hand
    handEl.innerHTML = myPlayer.hand.map((card, idx) => {
        const isSelected = selectedCards.has(idx);
        return `
            <div class="hand-card ${card.color} ${card.is_trump ? 'trump' : ''} ${isSelected ? 'selected' : ''}" 
                 onclick="toggleCardSelection(${idx})"
                 data-index="${idx}">
                <div class="card-rank">${card.rank_name}</div>
                <div class="card-suit">${card.suit_symbol}</div>
                ${card.is_trump ? '<div class="trump-marker">★</div>' : ''}
            </div>
        `;
    }).join('');
}

function updateActionPanel() {
    const hintEl = document.getElementById('action-hint');
    const buttonsEl = document.getElementById('action-buttons');
    
    console.log('=== updateActionPanel DEBUG ===');
    console.log('for_player:', gameState?.for_player);
    console.log('current_player:', gameState?.current_player);
    console.log('phase:', gameState?.phase);
    console.log('required_action:', gameState?.required_action);
    console.log('available_actions:', gameState?.available_actions);
    
    if (!gameState.for_player) {
        console.log('Hiding panel - no for_player');
        hintEl.textContent = 'Вы наблюдаете за игрой';
        buttonsEl.innerHTML = '';
        return;
    }
    
    const isMyTurn = gameState.current_player === gameState.for_player;
    const myPlayer = gameState.players.find(p => p.name === gameState.for_player);
    
    console.log('isMyTurn:', isMyTurn, 'myPlayer:', myPlayer?.name, 'is_defender:', myPlayer?.is_defender);
    
    if (!isMyTurn) {
        if (gameState.current_player === 'waiting') {
            hintEl.textContent = 'Ожидание...';
        } else {
            hintEl.textContent = `Ходит: ${gameState.current_player || 'неизвестно'}`;
        }
        buttonsEl.innerHTML = '';
        return;
    }
    
    // Формируем панель действий в зависимости от фазы
    const phase = gameState.phase;
    
    if (phase === 'waiting_for_attack') {
        hintEl.textContent = 'Выберите карты одного ранга для атаки';
        buttonsEl.innerHTML = `
            <button class="btn btn-primary" onclick="submitAttack()" ${selectedCards.size === 0 ? 'disabled' : ''}>
                ⚔️ Атаковать
            </button>
            <button class="btn btn-secondary" onclick="clearSelection()">
                Очистить выбор
            </button>
        `;
    } else if (phase === 'attack_in_progress') {
        hintEl.textContent = 'Перевести атаку или отбиваться?';
        
        // Находим карты для перевода
        const attackRank = gameState.attacking_cards[0]?.rank;
        const transferCards = myPlayer?.hand.filter(c => c.rank === attackRank) || [];
        
        let html = '';
        if (transferCards.length > 0) {
            html += `<div class="transfer-options"><span>Перевести:</span>`;
            transferCards.forEach((card, idx) => {
                html += `<button class="btn btn-transfer" onclick="submitTransfer(${myPlayer.hand.indexOf(card)})">
                    ${card.rank_name}${card.suit_symbol}
                </button>`;
            });
            html += `</div>`;
        }
        
        html += `
            <button class="btn btn-defend" onclick="submitDefend()">
                🛡️ Отбиваться
            </button>
        `;
        buttonsEl.innerHTML = html;
        
    } else if (phase === 'transfer_possible') {
        hintEl.textContent = 'Перевести атаку или отбиваться?';
        
        // Находим карты для перевода
        const attackRank = gameState.attacking_cards[0]?.rank;
        const transferCards = myPlayer?.hand.filter(c => c.rank === attackRank) || [];
        
        let html = '';
        if (transferCards.length > 0) {
            html += `<div class="transfer-options"><span>Перевести:</span>`;
            transferCards.forEach((card, idx) => {
                html += `<button class="btn btn-transfer" onclick="submitTransfer(${myPlayer.hand.indexOf(card)})">
                    ${card.rank_name}${card.suit_symbol}
                </button>`;
            });
            html += `</div>`;
        }
        
        html += `
            <button class="btn btn-defend" onclick="submitDefend()">
                🛡️ Отбиваться
            </button>
        `;
        buttonsEl.innerHTML = html;
        
    } else if (phase === 'beating_phase') {
        hintEl.textContent = 'Выберите атакующую карту, затем карту для покрытия';
        
        if (selectedAttackCard !== null && selectedCards.size > 0) {
            buttonsEl.innerHTML = `
                <button class="btn btn-primary" onclick="submitDefense()">
                    🛡️ Отбить карту
                </button>
                <button class="btn btn-secondary" onclick="clearSelection()">
                    Отмена
                </button>
            `;
        } else {
            buttonsEl.innerHTML = `
                <div class="defense-group">
                    <button class="btn btn-secondary" onclick="clearSelection()">
                        Сбросить выбор
                    </button>
                </div>
                <div class="take-group">
                    <button class="btn btn-take" onclick="submitTake()">
                        ⚠️ ВЗЯТЬ КАРТЫ
                    </button>
                </div>
            `;
        }
    } else if (phase === 'adding_phase') {
        hintEl.textContent = 'Подкинуть карты или пас?';
        
        // Проверяем, можем ли подкинуть
        const canAdd = gameState.available_actions.some(a => a.type === 'add');
        
        if (canAdd && selectedCards.size > 0) {
            buttonsEl.innerHTML = `
                <button class="btn btn-primary" onclick="submitAdd()">
                    ➕ Подкинуть
                </button>
                <button class="btn btn-secondary" onclick="clearSelection()">
                    Отмена
                </button>
                <button class="btn btn-pass" onclick="submitPass()">
                    ⏭️ Пас
                </button>
            `;
        } else {
            buttonsEl.innerHTML = `
                <button class="btn btn-pass" onclick="submitPass()">
                    ⏭️ Пас
                </button>
            `;
        }
    }
}

// ==================== ДЕЙСТВИЯ ИГРОКА ====================

function toggleCardSelection(index) {
    const myPlayer = gameState.players.find(p => p.name === gameState.for_player);
    if (!myPlayer || !myPlayer.hand) return;
    
    const phase = gameState.phase;
    
    if (phase === 'waiting_for_attack') {
        // Для атаки - выбираем карты одного ранга
        const selectedCard = myPlayer.hand[index];
        
        if (selectedCards.size === 0) {
            selectedCards.add(index);
        } else {
            // Проверяем, тот же ли ранг
            const firstIdx = Array.from(selectedCards)[0];
            const firstCard = myPlayer.hand[firstIdx];
            
            if (selectedCard.rank === firstCard.rank) {
                if (selectedCards.has(index)) {
                    selectedCards.delete(index);
                } else {
                    selectedCards.add(index);
                }
            } else {
                // Разный ранг - сбрасываем и выбираем новую
                selectedCards.clear();
                selectedCards.add(index);
            }
        }
    } else {
        // Для других фаз - просто выбор одной карты или множества
        if (selectedCards.has(index)) {
            selectedCards.delete(index);
        } else {
            selectedCards.add(index);
        }
    }
    
    updatePlayerHand();
    updateActionPanel();
}

function selectAttackCard(index) {
    if (selectedAttackCard === index) {
        selectedAttackCard = null;
    } else {
        selectedAttackCard = index;
    }
    updateTable();
    updateActionPanel();
}

function clearSelection() {
    selectedCards.clear();
    selectedAttackCard = null;
    updatePlayerHand();
    updateTable();
    updateActionPanel();
}

function submitAttack() {
    if (selectedCards.size === 0) return;
    
    const indices = Array.from(selectedCards).sort((a, b) => a - b);
    socket.emit('player_action', {
        action: 'attack',
        card_indices: indices
    });
}

function submitTransfer(cardIndex) {
    socket.emit('player_action', {
        action: 'transfer',
        card_index: cardIndex
    });
}

function submitDefend() {
    socket.emit('player_action', {
        action: 'defend'
    });
}

function submitDefense() {
    if (selectedAttackCard === null || selectedCards.size === 0) return;
    
    const coverIndex = Array.from(selectedCards)[0];
    socket.emit('player_action', {
        action: 'defend',
        attack_index: selectedAttackCard,
        cover_index: coverIndex
    });
}

function submitTake() {
    socket.emit('player_action', {
        action: 'take'
    });
}

function submitAdd() {
    if (selectedCards.size === 0) return;
    
    const indices = Array.from(selectedCards).sort((a, b) => a - b);
    socket.emit('player_action', {
        action: 'add',
        card_indices: indices
    });
}

function submitPass() {
    socket.emit('player_action', {
        action: 'pass'
    });
}

// ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====================


function showToast(message, type = 'info') {
    const toast = document.getElementById('toast');
    const messageEl = document.getElementById('toast-message');
    
    messageEl.textContent = message;
    toast.className = `toast ${type} show`;
    
    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}

function showGameOver(loserName) {
    document.getElementById('game-over-text').textContent = `Дурак: ${loserName}`;
    document.getElementById('game-over-modal').classList.add('active');
}

function returnToMenu() {
    document.getElementById('game-over-modal').classList.remove('active');
    showScreen('main-menu');
    currentRoom = null;
    gameState = null;
    selectedCards.clear();
    selectedAttackCard = null;
}

function newMultiplayerGame() {
    document.getElementById('game-over-modal').classList.remove('active');
    if (currentRoom) {
        showScreen('room-lobby');
    } else {
        showScreen('lobby-menu');
    }
}

function closeErrorModal() {
    document.getElementById('error-modal').classList.remove('active');
}

function showError(message) {
    document.getElementById('error-text').textContent = message;
    document.getElementById('error-modal').classList.add('active');
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ==================== ОДИНОЧНАЯ ИГРА (СТАРЫЙ API) ====================

// Для обратной совместимости с существующим API одиночной игры
async function loadInitialState() {
    try {
        const response = await fetch('/api/single/state');
        const state = await response.json();
        if (Object.keys(state).length > 0) {
            gameState = state;
            updateSingleGameUI();
        }
    } catch (error) {
        console.error('Error loading initial state:', error);
    }
}

// Загружаем состояние при старте
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', loadInitialState);
} else {
    loadInitialState();
}