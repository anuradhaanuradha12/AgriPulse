var WebSocket = require('ws');
var fs = require('fs');

var token = null;
var farmId = '6b0ecbb6d292ddc482e1b0b9';

// Login
fetch('http://localhost:5000/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email: 'ramesh@demo.farm', password: 'farmer123' })
}).then(function(r){ return r.json(); }).then(function(data){
  token = data.token;
  console.log('token got, len:', token.length);

  // Connect to chrome
  var ws = new WebSocket('ws://127.0.0.1:9222/devtools/page/BDC78A869DAF617A1CFF0AEBA006247D');
  ws.on('open', function(){
    console.log('ws open');
    ws.send(JSON.stringify({ id: 1, method: 'Page.enable', params: {} }));

    // Navigate to frontend
    setTimeout(function(){
      console.log('navigating to /...');
      ws.send(JSON.stringify({ id: 2, method: 'Page.navigate', params: { url: 'http://localhost:5173/' } }));
    }, 500);

    setTimeout(function(){
      // Inject auth
      console.log('injecting auth...');
      ws.send(JSON.stringify({ id: 3, method: 'Runtime.evaluate', params: {
        expression: 'localStorage.setItem("agripulse_token", "' + token + '"); localStorage.setItem("agripulse_farm", "' + farmId + '"); localStorage.setItem("agripulse_lang", "en"); true;'
      }}));
    }, 3500);

    setTimeout(function(){
      // Reload
      console.log('reloading...');
      ws.send(JSON.stringify({ id: 4, method: 'Page.navigate', params: { url: 'http://localhost:5173/' } }));
    }, 4000);

    setTimeout(function(){
      // Verify auth is in localStorage
      console.log('verifying auth...');
      ws.send(JSON.stringify({ id: 5, method: 'Runtime.evaluate', params: { expression: 'localStorage.getItem("agripulse_token")' } }));
      ws.send(JSON.stringify({ id: 6, method: 'Runtime.evaluate', params: { expression: 'localStorage.getItem("agripulse_farm")' } }));
    }, 7500);

    setTimeout(function(){
      console.log('capturing screenshot...');
      ws.send(JSON.stringify({ id: 8, method: 'Page.captureScreenshot', params: { format: 'png', fromSurface: true } }));
    }, 9000);

    ws.on('message', function(data){
      try {
        var msg = JSON.parse(data);
        if (msg.id >= 2 && msg.id <= 7 && msg.result) {
          console.log('eval id=' + msg.id + ':', JSON.stringify(msg.result.result || msg.result).substring(0, 200));
        }
        if (msg.method === 'Page.frameNavigated') {
          console.log('NAV:', msg.params.frame.url);
        } else if (msg.method === 'Page.loadEventFired') {
          console.log('LOADED at:', msg.params.timestamp);
        }
        if (msg.id === 8 && msg.result && msg.result.data) {
          console.log('SCREENSHOT! base64 len:', msg.result.data.length);
          var png = Buffer.from(msg.result.data, 'base64');
          console.log('PNG bytes:', png.length);
          fs.writeFileSync('agripulse/screenshots/verify-test.png', png);
          console.log('SAVED verify-test.png');
          if (png.length > 20) {
            // Read PNG dimensions from IHDR
            if (png[12] === 0x49 && png[13] === 0x48 && png[14] === 0x44 && png[15] === 0x52) {
              var w = png.readUInt32BE(16);
              var h = png.readUInt32BE(20);
              console.log('PNG dimensions:', w, 'x', h);
            }
          }
        }
      } catch(e){}
    });
  });
  ws.on('error', function(e){ console.log('ws error:', e.message); });
  ws.on('close', function(){ console.log('ws closed'); });
}).catch(function(e){ console.error('error:', e.message); });
setTimeout(function(){ console.log('ending after 25s'); }, 25000);
