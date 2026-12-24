#!/data/data/com.termux/files/usr/bin/bash
# Saddiest Media DW — bot control script
# Usage: ./botctl.sh start | stop | restart | status | logs | killall

DIR="$HOME/Saddiest-media-download-bot"
cd "$DIR" || exit 1

LOG="$DIR/bot.log"
PIDFILE="$DIR/bot.pid"

stop_bot() {
    echo "🛑 Stopping all bot instances..."
    pkill -9 -f "bot.main" 2>/dev/null || true
    pkill -9 -f "python3 -m bot" 2>/dev/null || true
    pkill -9 -f "bot/main.py" 2>/dev/null || true
    sleep 2
    rm -f "$PIDFILE"
    if ps aux | grep -E "bot\.main|python3 -m bot" | grep -v grep >/dev/null 2>&1; then
        echo "⚠️  Kuch process abhi bhi chal raha hai:"
        ps aux | grep -E "bot\.main|python3 -m bot" | grep -v grep
    else
        echo "✅ Sab bot processes band ho gaye."
    fi
}

start_bot() {
    if ps aux | grep -E "bot\.main|python3 -m bot" | grep -v grep >/dev/null 2>&1; then
        echo "⚠️  Bot pehle se chal raha hai. Pehle 'stop' karo."
        return 1
    fi
    echo "🚀 Starting bot..."
    nohup python3 -m bot.main > "$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    sleep 4
    if ps -p "$(cat $PIDFILE)" >/dev/null 2>&1; then
        echo "✅ Bot chalu ho gaya. PID: $(cat $PIDFILE)"
        echo "---- last log ----"
        tail -n 8 "$LOG"
    else
        echo "❌ Bot start hote hi band ho gaya. Log dekh:"
        tail -n 20 "$LOG"
        return 1
    fi
}

restart_bot() {
    stop_bot
    echo ""
    start_bot
}

status_bot() {
    echo "📊 Status:"
    if ps aux | grep -E "bot\.main|python3 -m bot" | grep -v grep >/dev/null 2>&1; then
        echo "🟢 Bot chal raha hai:"
        ps aux | grep -E "bot\.main|python3 -m bot" | grep -v grep
        [ -f "$PIDFILE" ] && echo "PID file: $(cat $PIDFILE)"
    else
        echo "🔴 Bot band hai."
    fi
}

case "$1" in
    start)    start_bot ;;
    stop)     stop_bot ;;
    restart)  restart_bot ;;
    status)   status_bot ;;
    logs)     tail -n 40 "$LOG" ;;
    follow)   tail -f "$LOG" ;;
    killall)  stop_bot ;;
    *)
        echo "Usage: ./botctl.sh {start|stop|restart|status|logs|follow|killall}"
        echo ""
        echo "  start    → bot chalao (agar pehle se chale toh warn karega)"
        echo "  stop     → sab bot instances band karo"
        echo "  restart  → stop + start (sabse safe)"
        echo "  status   → chal raha hai ya nahi"
        echo "  logs     → last 40 lines"
        echo "  follow   → live log (Ctrl+C se bahar)"
        echo "  killall  → sab forcefully band"
        ;;
esac
