/**
 * Log Parser for Переводной Дурак
 * Parses game log files and extracts game events
 */

class LogParser {
    constructor() {
        this.suitSymbols = {
            '♠': 'spades',
            '♥': 'hearts', 
            '♦': 'diamonds',
            '♣': 'clubs'
        };
        this.rankValues = {
            '6': 6, '7': 7, '8': 8, '9': 9, '10': 10,
            'J': 11, 'Q': 12, 'K': 13, 'A': 14,
            'J♠': 11, 'Q♥': 12, 'K♦': 13, 'A♣': 14
        };
        // Player name to index mapping - populated from game start
        this.nameToIndex = new Map();
    }
    
    /**
     * Reset state for new log parsing
     */
    reset() {
        this.nameToIndex = new Map();
    }
    
    /**
     * Get player index by name
     */
    getPlayerIndex(playerName) {
        return this.nameToIndex.get(playerName) ?? -1;
    }
    
    /**
     * Register players from game start and build name mapping
     */
    registerPlayers(players) {
        this.nameToIndex.clear();
        players.forEach((name, idx) => {
            this.nameToIndex.set(name, idx);
        });
    }

    /**
     * Parse a card string like "7♠" or "10♦"
     */
    parseCard(cardStr) {
        if (!cardStr) return null;
        
        // Match rank and suit
        const match = cardStr.match(/^([6789JQKA]|10)([♠♥♦♣])$/);
        if (!match) return null;
        
        const rank = match[1];
        const suit = match[2];
        
        return {
            rank: rank,
            suit: suit,
            suitName: this.suitSymbols[suit],
            isRed: suit === '♥' || suit === '♦',
            str: cardStr
        };
    }

    /**
     * Parse multiple cards from string like "[7♠, A♣, K♦]"
     */
    parseCards(cardsStr) {
        if (!cardsStr || cardsStr === '[пусто]') return [];
        
        // Extract cards between brackets
        const match = cardsStr.match(/\[(.*?)\]/);
        if (!match) return [];
        
        const cardsPart = match[1];
        // Split by comma and parse each card
        return cardsPart.split(',').map(c => {
            const trimmed = c.trim();
            // Remove any extra characters
            const cleanCard = trimmed.replace(/[^6789JQKA10♠♥♦♣]/g, '');
            return this.parseCard(cleanCard);
        }).filter(c => c !== null);
    }

    /**
     * Parse a single line from the log
     */
    parseLine(line) {
        const timestamp = line.match(/^\[([\d-]+ [\d:]+)\]/)?.[1] || '';
        const content = line.replace(/^\[[\d-]+ [\d:]+\]\s*/, '');
        
        // Helper: extract player name and get index from mapping
        const getPlayerInfo = (name) => {
            const index = this.getPlayerIndex(name);
            return { name, index };
        };
        
        // Game start
        if (content.includes('ИГРА НАЧАТА') || content.trim().startsWith('Игроки:')) {
            const playerMatch = content.match(/Игроки:\s*(.+)/);
            let players = [];
            if (playerMatch) {
                players = playerMatch[1].split(',').map(s => s.trim()).filter(s => s.length > 0);
            }
            return {
                type: 'game_start',
                timestamp,
                players,
                description: 'Игра началась'
            };
        }

        // Trump suit
        if (content.includes('КОЗЫРЬ:')) {
            const trumpMatch = content.match(/КОЗЫРЬ:\s*(\S+)\s*\(([♠♥♦♣])\)/);
            if (trumpMatch) {
                return {
                    type: 'trump_set',
                    timestamp,
                    trumpSuit: trumpMatch[2],
                    trumpName: trumpMatch[1],
                    description: `Козырь: ${trumpMatch[1]} ${trumpMatch[2]}`
                };
            }
        }

        // Card dealing (РАЗДАЧА) - supports any player name
        if (content.includes('РАЗДАЧА')) {
            // Match any player name (non-space characters) followed by "получил"
            const playerMatch = content.match(/^([^ ]+) получил (.+)/);
            if (playerMatch) {
                const playerInfo = getPlayerInfo(playerMatch[1]);
                const cards = this.parseCards(playerMatch[2]);
                return {
                    type: 'deal',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    cards,
                    description: `${playerInfo.name} получает ${cards.length} карт`
                };
            }
        }

        // Hand update (РУКА) - supports any player name in brackets
        if (content.includes('РУКА [')) {
            const playerMatch = content.match(/РУКА \[([^\]]+)\]:\s*(\d+) карт\s*(.+)/);
            if (playerMatch) {
                const playerInfo = getPlayerInfo(playerMatch[1]);
                const cardCount = parseInt(playerMatch[2]);
                const cardsStr = playerMatch[3];
                const cards = cardsStr === '[пусто]' ? [] : this.parseCards(cardsStr);
                
                return {
                    type: 'hand_update',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    cardCount,
                    cards,
                    description: `Обновление руки ${playerInfo.name}: ${cardCount} карт`
                };
            }
        }

        // Attack (АТАКА) - supports any player name (may have spaces like "Игрок 4")
        if (content.includes('АТАКА:')) {
            const playerMatch = content.match(/АТАКА:\s+(.+?)\s+клад[её]т\s+(.+)/);
            if (playerMatch) {
                const playerInfo = getPlayerInfo(playerMatch[1].trim());
                const cards = this.parseCards(playerMatch[2]);
                const rankMatch = content.match(/\(ранг:\s*([\dJQKA]+)\)/);
                return {
                    type: 'attack',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    cards,
                    rank: rankMatch ? rankMatch[1] : null,
                    description: `${playerInfo.name} атакует: ${cards.map(c => c.str).join(', ')}`
                };
            }
        }

        // Transfer (ПЕРЕВОД) - supports any player names (may have spaces)
        if (content.includes('ПЕРЕВОД:')) {
            const transferMatch = content.match(/ПЕРЕВОД:\s+(.+?)\s+→\s+(.+?)\s+картой\s+(.+)/);
            if (transferMatch) {
                const fromInfo = getPlayerInfo(transferMatch[1].trim());
                const toInfo = getPlayerInfo(transferMatch[2].trim());
                const card = this.parseCard(transferMatch[3].trim());
                return {
                    type: 'transfer',
                    timestamp,
                    fromPlayer: fromInfo.index,
                    toPlayer: toInfo.index,
                    card,
                    fromName: fromInfo.name,
                    toName: toInfo.name,
                    description: `${fromInfo.name} переводит → ${toInfo.name} (${card.str})`
                };
            }
        }

        // Refuse transfer (ОТКАЗ ОТ ПЕРЕВОДА) - supports any player name
        if (content.includes('ОТКАЗ ОТ ПЕРЕВОДА:')) {
            const playerMatch = content.match(/ОТКАЗ ОТ ПЕРЕВОДА:\s+(.+?)\s+\(/);
            const isDefending = content.includes('отбиваться');
            const isTaking = content.includes('взять карты');
            
            if (playerMatch) {
                const playerInfo = getPlayerInfo(playerMatch[1].trim());
                let action = '';
                if (isDefending) action = 'отбивается';
                else if (isTaking) action = 'берёт карты';
                
                return {
                    type: 'transfer_refuse',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    isDefending,
                    isTaking,
                    description: `${playerInfo.name}: ${action}`
                };
            }
        }

        // Beat card (ОТБИТО) - supports any player name
        if (content.includes('ОТБИТО:')) {
            const match = content.match(/ОТБИТО:\s+(.+?)\s+покрывает\s+(.+?)\s+картой\s+(.+)/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                const attackCard = this.parseCard(match[2].trim());
                const coverCard = this.parseCard(match[3].trim());
                return {
                    type: 'beat',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    attackCard,
                    coverCard,
                    description: `${playerInfo.name}: ${attackCard.str} → ${coverCard.str}`
                };
            }
        }

        // Add cards (ПОДКИДЫВАНИЕ) - supports any player name
        if (content.includes('ПОДКИДЫВАНИЕ:')) {
            const match = content.match(/ПОДКИДЫВАНИЕ:\s+(.+?)\s+подкидывает\s+(.+)/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                const cards = this.parseCards(match[2]);
                return {
                    type: 'add',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    cards,
                    description: `${playerInfo.name} подкидывает: ${cards.map(c => c.str).join(', ')}`
                };
            }
        }

        // Take cards (ВЗЯТИЕ) - supports any player name
        if (content.includes('ВЗЯТИЕ:')) {
            const match = content.match(/ВЗЯТИЕ:\s+(.+?)\s+забирает\s+(.+)/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                const cards = this.parseCards(match[2]);
                return {
                    type: 'take',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    cards,
                    description: `${playerInfo.name} забирает ${cards.length} карт`
                };
            }
        }

        // Round end (КОН КОНЧИЛСЯ) - supports any player name
        if (content.includes('КОН КОНЧИЛСЯ:')) {
            const match = content.match(/КОН КОНЧИЛСЯ:\s+(.+?)\s+успешно/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                return {
                    type: 'round_end_success',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    description: `${playerInfo.name} успешно отбился`
                };
            }
        }

        // Draw cards (ДОБОР) - supports any player name
        if (content.includes('ДОБОР:')) {
            const match = content.match(/ДОБОР:\s+(.+?)\s+бер[её]т\s+(\d+)\s+карт\s+(.+)/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                const count = parseInt(match[2]);
                const cards = this.parseCards(match[3]);
                return {
                    type: 'draw',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    count,
                    cards,
                    description: `${playerInfo.name} добирает ${count} карт`
                };
            }
        }

        // Deck update
        if (content.includes('КОЛОДА:')) {
            const match = content.match(/КОЛОДА:\s*(\d+) карт/);
            if (match) {
                return {
                    type: 'deck_update',
                    timestamp,
                    count: parseInt(match[1]),
                    description: `В колоде ${match[1]} карт`
                };
            }
        }

        // Phase change (ФАЗА)
        if (content.includes('ФАЗА:')) {
            const match = content.match(/ФАЗА:\s*(\S+)\s*→\s*(\S+)/);
            if (match) {
                const phaseNames = {
                    'waiting_for_attack': 'Ожидание атаки',
                    'attack_in_progress': 'Атака',
                    'transfer_possible': 'Возможен перевод',
                    'beating_phase': 'Отбивание',
                    'adding_phase': 'Подкидывание',
                    'round_end': 'Конец кона',
                    'game_over': 'Игра окончена'
                };
                return {
                    type: 'phase_change',
                    timestamp,
                    fromPhase: match[1],
                    toPhase: match[2],
                    fromPhaseName: phaseNames[match[1]] || match[1],
                    toPhaseName: phaseNames[match[2]] || match[2],
                    description: `Фаза: ${phaseNames[match[1]] || match[1]} → ${phaseNames[match[2]] || match[2]}`
                };
            }
        }

        // Next attacker - supports any player name (may have spaces like "Игрок 1")
        if (content.includes('СЛЕДУЮЩИЙ АТАКУЮЩИЙ:')) {
            const match = content.match(/СЛЕДУЮЩИЙ АТАКУЮЩИЙ:\s+(.+?)\s+\(/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                return {
                    type: 'next_attacker',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    description: `Следующий атакующий: ${playerInfo.name}`
                };
            }
        }

        // Player out - supports any player name
        if (content.includes('ВЫШЕЛ')) {
            const match = content.match(/^(.+?):\s*ВЫШЕЛ/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                return {
                    type: 'player_out',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    description: `${playerInfo.name} вышел из игры!`
                };
            }
        }

        // Game over - supports any player name
        if (content.includes('ИГРА ОКОНЧЕНА:')) {
            const match = content.match(/ИГРА ОКОНЧЕНА:\s+(.+?)\s+-\s*ДУРАК!/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                return {
                    type: 'game_over',
                    timestamp,
                    loserIndex: playerInfo.index,
                    loserName: playerInfo.name,
                    description: `ИГРА ОКОНЧЕНА! Дурак: ${playerInfo.name}`
                };
            }
        }

        // First move info - supports any player name (may have spaces before parenthesis)
        if (content.includes('ПЕРВЫЙ ХОД:')) {
            const match = content.match(/ПЕРВЫЙ ХОД:\s+(.+?)\s+\(/);
            if (match) {
                const playerInfo = getPlayerInfo(match[1].trim());
                return {
                    type: 'first_move',
                    timestamp,
                    playerIndex: playerInfo.index,
                    playerName: playerInfo.name,
                    description: `Первый ход: ${playerInfo.name}`
                };
            }
        }

        return null;
    }

    /**
     * Parse entire log content
     */
    parse(logContent) {
        // Reset state for new log
        this.reset();
        
        const lines = logContent.split('\n').filter(line => line.trim());
        const events = [];
        
        for (const line of lines) {
            const event = this.parseLine(line);
            if (event) {
                // Register players when we see game_start
                if (event.type === 'game_start' && event.players.length > 0) {
                    this.registerPlayers(event.players);
                }
                events.push(event);
            }
        }

        // Build game states from events
        return this.buildGameStates(events);
    }

    /**
     * Build game states from parsed events
     */
    buildGameStates(events) {
        const states = [];
        let currentState = {
            phase: 'waiting_for_attack',
            phaseName: 'Ожидание атаки',
            trump: null,
            deckCount: 0,
            players: [],
            table: {
                attacking: [],
                beaten: []
            },
            discarded: [], // Бито - карты вышедшие из игры
            discardedCount: 0,
            transferChain: [],
            availableRanks: [],
            attacker: null,
            defender: null
        };

        // Track current hands
        const hands = new Map(); // playerIndex -> cards[]
        
        // Track discarded cards (Бито)
        const discarded = [];
        
        for (const event of events) {
            const newState = this.cloneState(currentState);

            switch (event.type) {
                case 'game_start':
                    newState.players = event.players.map((name, idx) => ({
                        name: name,
                        index: idx,
                        cardCount: 0,
                        isOut: false,
                        isAttacker: false,
                        isDefender: false
                    }));
                    break;

                case 'trump_set':
                    newState.trump = {
                        suit: event.trumpSuit,
                        name: event.trumpName
                    };
                    break;

                case 'deal':
                    // Initialize or update hand
                    if (!hands.has(event.playerIndex)) {
                        hands.set(event.playerIndex, []);
                    }
                    const hand = hands.get(event.playerIndex);
                    for (const card of event.cards) {
                        if (!this.cardInHand(hand, card)) {
                            hand.push(card);
                        }
                    }
                    this.updatePlayerHand(newState, event.playerIndex, hand);
                    break;

                case 'hand_update':
                    // Replace entire hand
                    hands.set(event.playerIndex, [...event.cards]);
                    this.updatePlayerHand(newState, event.playerIndex, event.cards);
                    break;

                case 'attack':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        newState.attacker = event.playerIndex;
                        newState.defender = this.getNextPlayer(newState, event.playerIndex);
                        newState.table.attacking = [...event.cards];
                        newState.players[event.playerIndex].isAttacker = true;
                        if (newState.defender !== null && newState.defender < newState.players.length) {
                            newState.players[newState.defender].isDefender = true;
                        }
                        
                        // Remove cards from attacker's hand
                        const attackerHand = hands.get(event.playerIndex) || [];
                        for (const card of event.cards) {
                            this.removeCardFromHand(attackerHand, card);
                        }
                        this.updatePlayerHand(newState, event.playerIndex, attackerHand);
                    }
                    break;

                case 'transfer':
                    if (event.fromPlayer >= 0 && event.fromPlayer < newState.players.length &&
                        event.toPlayer >= 0 && event.toPlayer < newState.players.length) {
                        // Move cards from one player to defender
                        const fromHand = hands.get(event.fromPlayer) || [];
                        this.removeCardFromHand(fromHand, event.card);
                        this.updatePlayerHand(newState, event.fromPlayer, fromHand);
                        
                        // Add to table
                        newState.table.attacking.push(event.card);
                        
                        // Update transfer chain
                        if (!newState.transferChain.includes(event.fromName)) {
                            newState.transferChain.push(event.fromName);
                        }
                        
                        // Change defender
                        if (newState.defender !== null && newState.defender < newState.players.length) {
                            newState.players[newState.defender].isDefender = false;
                        }
                        newState.defender = event.toPlayer;
                        newState.players[event.toPlayer].isDefender = true;
                    }
                    break;

                case 'beat':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        // Move card from table to beaten
                        const attackIdx = newState.table.attacking.findIndex(c => 
                            c.str === event.attackCard.str
                        );
                        if (attackIdx >= 0) {
                            newState.table.attacking.splice(attackIdx, 1);
                        }
                        
                        newState.table.beaten.push({
                            attack: event.attackCard,
                            cover: event.coverCard
                        });
                        
                        // Remove cover card from defender's hand
                        const defenderHand = hands.get(event.playerIndex) || [];
                        this.removeCardFromHand(defenderHand, event.coverCard);
                        this.updatePlayerHand(newState, event.playerIndex, defenderHand);
                        
                        // Update available ranks
                        this.updateAvailableRanks(newState);
                    }
                    break;

                case 'add':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        // Add cards to table
                        for (const card of event.cards) {
                            newState.table.attacking.push(card);
                            
                            // Remove from player's hand
                            const adderHand = hands.get(event.playerIndex) || [];
                            this.removeCardFromHand(adderHand, card);
                            this.updatePlayerHand(newState, event.playerIndex, adderHand);
                        }
                        this.updateAvailableRanks(newState);
                    }
                    break;

                case 'take':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        // Defender takes all cards from table
                        const takerHand = hands.get(event.playerIndex) || [];
                        
                        // Add attacking cards
                        for (const card of newState.table.attacking) {
                            if (!this.cardInHand(takerHand, card)) {
                                takerHand.push(card);
                            }
                        }
                        
                        // Add beaten pairs
                        for (const pair of newState.table.beaten) {
                            if (!this.cardInHand(takerHand, pair.attack)) {
                                takerHand.push(pair.attack);
                            }
                            if (!this.cardInHand(takerHand, pair.cover)) {
                                takerHand.push(pair.cover);
                            }
                        }
                        
                        this.updatePlayerHand(newState, event.playerIndex, takerHand);
                        
                        // Clear table
                        newState.table.attacking = [];
                        newState.table.beaten = [];
                        newState.transferChain = [];
                        newState.availableRanks = [];
                    }
                    break;

                case 'round_end_success':
                    // Move all beaten cards to discarded (Бито)
                    for (const pair of newState.table.beaten) {
                        discarded.push(pair.attack);
                        discarded.push(pair.cover);
                    }
                    
                    // Update state
                    newState.discarded = [...discarded];
                    newState.discardedCount = discarded.length;
                    
                    // Clear table
                    newState.table.attacking = [];
                    newState.table.beaten = [];
                    newState.transferChain = [];
                    newState.availableRanks = [];
                    
                    // Reset roles
                    if (newState.players && newState.players.length > 0) {
                        newState.players.forEach(p => {
                            p.isAttacker = false;
                            p.isDefender = false;
                        });
                    }
                    break;

                case 'draw':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        // Add cards to player's hand
                        const drawerHand = hands.get(event.playerIndex) || [];
                        for (const card of event.cards) {
                            if (!this.cardInHand(drawerHand, card)) {
                                drawerHand.push(card);
                            }
                        }
                        this.updatePlayerHand(newState, event.playerIndex, drawerHand);
                    }
                    break;

                case 'deck_update':
                    newState.deckCount = event.count;
                    break;

                case 'phase_change':
                    newState.phase = event.toPhase;
                    newState.phaseName = event.toPhaseName;
                    break;

                case 'next_attacker':
                    if (newState.players && newState.players.length > 0) {
                        newState.players.forEach(p => {
                            p.isAttacker = false;
                            p.isDefender = false;
                        });
                    }
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        newState.attacker = event.playerIndex;
                        newState.players[event.playerIndex].isAttacker = true;
                    }
                    break;

                case 'player_out':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        newState.players[event.playerIndex].isOut = true;
                        hands.set(event.playerIndex, []);
                        this.updatePlayerHand(newState, event.playerIndex, []);
                    }
                    break;

                case 'first_move':
                    if (event.playerIndex >= 0 && event.playerIndex < newState.players.length) {
                        newState.attacker = event.playerIndex;
                        newState.players[event.playerIndex].isAttacker = true;
                    }
                    break;
            }

            // Add hands to state
            newState.hands = new Map(hands);
            
            // Add event info
            newState.lastEvent = event;
            
            states.push(newState);
            currentState = newState;
        }

        return {
            events,
            states,
            finalState: currentState
        };
    }

    /**
     * Clone game state
     */
    cloneState(state) {
        return {
            phase: state.phase,
            phaseName: state.phaseName,
            trump: state.trump ? { ...state.trump } : null,
            deckCount: state.deckCount,
            players: state.players.map(p => ({ ...p })),
            table: {
                attacking: [...state.table.attacking],
                beaten: state.table.beaten.map(b => ({ ...b }))
            },
            discarded: [...state.discarded],
            discardedCount: state.discardedCount,
            transferChain: [...state.transferChain],
            availableRanks: [...state.availableRanks],
            attacker: state.attacker,
            defender: state.defender,
            hands: state.hands ? new Map(state.hands) : new Map()
        };
    }

    /**
     * Update player hand in state
     */
    updatePlayerHand(state, playerIndex, cards) {
        if (state.players[playerIndex]) {
            state.players[playerIndex].cardCount = cards.length;
            state.players[playerIndex].hand = [...cards];
        }
    }

    /**
     * Check if card is in hand
     */
    cardInHand(hand, card) {
        return hand.some(c => c.str === card.str);
    }

    /**
     * Remove card from hand
     */
    removeCardFromHand(hand, card) {
        const idx = hand.findIndex(c => c.str === card.str);
        if (idx >= 0) {
            hand.splice(idx, 1);
        }
    }

    /**
     * Update available ranks based on table cards
     */
    updateAvailableRanks(state) {
        const ranks = new Set();
        
        // From attacking cards
        for (const card of state.table.attacking) {
            ranks.add(card.rank);
        }
        
        // From beaten pairs
        for (const pair of state.table.beaten) {
            ranks.add(pair.attack.rank);
            ranks.add(pair.cover.rank);
        }
        
        state.availableRanks = Array.from(ranks);
    }

    /**
     * Get next player after given player
     */
    getNextPlayer(state, currentPlayer) {
        const numPlayers = state.players.length;
        for (let i = 1; i < numPlayers; i++) {
            const next = (currentPlayer + i) % numPlayers;
            if (!state.players[next].isOut) {
                return next;
            }
        }
        return null;
    }
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = LogParser;
}