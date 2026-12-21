// Последние 10 пропущенных запросов каждого IP за скользящие 60 секунд.
function blocked(r) {
    const now = Date.now();
    const ip = r.remoteAddress;
    const history = ngx.shared.requests;
    const recent = JSON.parse(history.get(ip) || "[]").filter(t => now - t < 60000);
    if (recent.length >= 10) return "1";
    recent.push(now);
    history.set(ip, JSON.stringify(recent));
    return "0";
}

export default { blocked };
