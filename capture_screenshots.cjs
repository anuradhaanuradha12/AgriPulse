var WebSocket = require('ws');
var fs = require('fs');
var path = require('path');

var FRONTEND = 'http://localhost:5173';
var BACKEND = 'http://localhost:5000';
var SCREENSHOT_DIR = path.join(__dirname, 'screenshots');
var DEBUG_PORT = 9222;

// Ensure screenshots dir exists
try { fs.mkdirSync(SCREENSHOT_DIR, { recursive: true }); } catch (e) {}

// Login and get token
async function login() {
    console.log('logging in as ramesh@demo.farm');
    var res = await fetch(BACKEND + '/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: 'ramesh@demo.farm', password: 'farmer123' })
    });
    var data = await res.json();
    if (!res.ok || !data.token) {
        throw new Error('Login failed: ' + JSON.stringify(data));
    }
    return data.token;
}

// Get farm ID for ramesh
async function getFarmId(token) {
    console.log('getting farms for ramesh');
    var res = await fetch(BACKEND + '/api/farms', {
        headers: { 'Authorization': 'Bearer ' + token }
    });
    var data = await res.json();
    if (!res.ok || !data.farms || data.farms.length === 0) {
        throw new Error('No farms found');
    }
    return data.farms[0].id;
}

// Post a soil reading to the farm
async function postSoilReading(token, farmId) {
    console.log('posting soil reading to farm ' + farmId);
    var soilData = {
        nitrogen: 30, phosphorus: 45, potassium: 90,
        soil_ph: 5.2,
        soil_moisture: 22,
        soil_temp: 28,
        air_temp: 39,
        air_humidity: 86,
    };
        var res = await fetch(BACKEND + '/api/soil/data/' + farmId, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
        },
        body: JSON.stringify(soilData)
    });
    var data = await res.json();
    if (!res.ok) {
        throw new Error('Soil reading failed: ' + JSON.stringify(data) + ' status=' + res.status);
    }
    console.log('posted soil reading, entry:', JSON.stringify(data.entry || data));
    return data;
}

// CDP helper: send a command and wait for the response
function sendCommand(ws, id, method, params) {
    return new Promise((resolve, reject) => {
        var timeout = setTimeout(() => {
            reject(new Error('timeout waiting for response id=' + id));
        }, 8000);
        ws.on('message', function onMsg(data) {
            try {
                var msg = JSON.parse(data);
                if (msg.id === id) {
                    clearTimeout(timeout);
                    ws.removeListener('message', onMsg);
                    resolve(msg);
                }
            } catch (e) {}
        });
        ws.send(JSON.stringify({ id: id, method: method, params: params || {} }));
    });
}

function sendCommandNoReply(ws, id, method, params) {
    return new Promise((resolve) => {
        var timeout = setTimeout(() => {
            resolve();
        }, 2000);
        ws.on('message', function onMsg(data) {
            try {
                var msg = JSON.parse(data);
                if (msg.id === id) {
                    clearTimeout(timeout);
                    ws.removeListener('message', onMsg);
                    resolve();
                }
            } catch (e) {}
        });
        ws.send(JSON.stringify({ id: id, method: method, params: params || {} }));
    });
}

// Inject auth into page via Runtime.evaluate
async function injectAuth(ws, token, farmId) {
    console.log('injecting auth into page...');
        var res = await sendCommand(ws, 100, 'Runtime.evaluate', {
        expression: 'localStorage.setItem("agripulse_token", "' + token + '"); localStorage.setItem("agripulse_farm", "' + farmId + '"); localStorage.setItem("agripulse_lang", "en");'
    });
    console.log('auth injected:', res.result ? 'OK' : 'no result');
}

// Navigate and capture screenshot
async function capturePage(ws, url, filename, waitMs) {
    console.log('capturing ' + url + ' -> ' + filename);
    try {
        await sendCommandNoReply(ws, 200, 'Page.navigate', { url: url });
        if (waitMs) await new Promise(r => setTimeout(r, waitMs));
        var res = await sendCommand(ws, 201, 'Page.captureScreenshot', {
            format: 'png',
            fromSurface: true,
            fullPage: false
        });
        if (res.result && res.result.data) {
            var png = Buffer.from(res.result.data, 'base64');
            var filePath = path.join(SCREENSHOT_DIR, filename);
            fs.writeFileSync(filePath, png);
            console.log('  saved ' + filePath + ' (' + png.length + ' bytes)');
            return png.length;
        } else {
            console.log('  captureScreenshot returned no data');
            return 0;
        }
    } catch (e) {
        console.log('  capture failed for ' + url + ': ' + e.message);
        return 0;
    }
}

async function main() {
    console.log('chromePath: C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe');
    console.log('CDP port:', DEBUG_PORT);

    // Login
    var token = await login();
    console.log('logged in, token_len', token.length);

    // Get farm ID
    var farmId = await getFarmId(token);
    console.log('farms: 1 first farm id:', farmId);

    // Post soil reading (Table VI numbers)
    await postSoilReading(token, farmId);
    console.log('soil reading posted');

    // Find chrome targets
    var targetsRes = await fetch('http://127.0.0.1:' + DEBUG_PORT + '/json/list');
    var targets = await targetsRes.json();
    console.log('targets found:', targets.length);

    var page = targets.find(t => t.type === 'page');
    if (!page) {
        throw new Error('No page target found');
    }
    console.log('page:', page.url, 'ws:', page.webSocketDebuggerUrl);

    // Connect to page via WebSocket
    console.log('connecting to page ws...');
    var ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
        ws.on('open', resolve);
        ws.on('error', reject);
        setTimeout(() => { reject(new Error('ws connect timeout')); }, 5000);
    });
    console.log('ws connected');

    // Enable Page domain
    await sendCommand(ws, 1, 'Page.enable', {});
    console.log('Page.enabled');

    // Navigate to frontend root FIRST (before auth injection) so page has proper origin
    console.log('navigating to frontend root to establish origin...');
    await sendCommandNoReply(ws, 10, 'Page.navigate', { url: FRONTEND + '/' });
    await new Promise(r => setTimeout(r, 3000)); // wait for page to load
    console.log('page loaded, origin should be established');

    // Now inject auth (after page is loaded from localhost origin)
    await injectAuth(ws, token, farmId);
    await new Promise(r => setTimeout(r, 500));
    console.log('auth injected');

    // Reload the page so auth takes effect
    console.log('reloading page with auth...');
    await sendCommandNoReply(ws, 20, 'Page.navigate', { url: FRONTEND + '/' });
    await new Promise(r => setTimeout(r, 3000));
    console.log('page reloaded');

    // Capture dashboard
    var dashboardSize = await capturePage(ws, FRONTEND + '/', '01-dashboard.png', 1000);
    console.log('dashboard screenshot size:', dashboardSize);

    // Weather page
    var weatherSize = await capturePage(ws, FRONTEND + '/weather', '02-weather.png', 2500);
    console.log('weather screenshot size:', weatherSize);

    // Crop recommendation page
    var cropSize = await capturePage(ws, FRONTEND + '/crops', '03-crops.png', 2500);
    console.log('crop recommendation screenshot size:', cropSize);

    // Irrigation page
    var irrigationSize = await capturePage(ws, FRONTEND + '/irrigation', '04-irrigation.png', 2500);
    console.log('irrigation screenshot size:', irrigationSize);

    // Soil page (fertilizer plan)
    var soilSize = await capturePage(ws, FRONTEND + '/soil', '05-soil.png', 2500);
    console.log('soil/fertilizer screenshot size:', soilSize);

    // Close ws
    ws.close();
    console.log('done - all 5 screenshots captured');
}

main().catch(function(e) {
    console.error('FATAL:', e.message);
    console.error(e.stack);
    process.exit(1);
});
