"""Optional process-isolated Stockfish oracle. Never assume a canvas move is legal."""
from pathlib import Path


def validate_position(fen: str, moves: list[str], stockfish: Path | None = None, seconds=0.1):
    import chess
    import chess.engine
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("Invalid chess position")
    history = []
    for move in moves:
        value = chess.Move.from_uci(move)
        legal = value in board.legal_moves
        history.append({"move": move, "legal": legal})
        if not legal:
            break
        board.push(value)
    result = {"moves": history, "checkmate": board.is_checkmate(), "stalemate": board.is_stalemate(), "fen": board.fen(), "stockfish": "not_run"}
    if stockfish:
        with chess.engine.SimpleEngine.popen_uci(str(stockfish)) as engine:
            engine.configure({"Threads": 1, "Hash": 32})
            info = engine.analyse(board, chess.engine.Limit(time=min(seconds, 2)))
            result.update(stockfish=engine.id, score=str(info["score"]), principal_variation=[m.uci() for m in info.get("pv", [])])
    return result
