var WebSocket = require('ws');

fetch('http://localhost:5000/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email: 'ramesh@demo.farm', password: 'farmer123' })
}).then(function(r){ return r.json(); }).then(function(data){
  var token = data.token;
  console.log('token:', token.substring(0, 50) + '...');

  var ws = new WebSocket('ws://127.0.0.1:9222/devtools/page/BDC78A869DAF617A1CFF0AEBA006247D');
  ws.on('open', function(){
    console.log('ws open');
    ws.send(JSON.stringify({ id: 1, method: 'Page.enable', params: {} }));

    // Check current URL
    ws.send(JSON.stringify({ id: 2, method: 'Runtime.evaluate', params: { expression: 'location.href' } }));

    // Navigate to frontend
    setTimeout(function(){
      console.log('navigating to frontend...');
      ws.send(JSON.stringify({ id: 3, method: 'Page.navigate', params: { url: 'http://localhost:5173/' } }));
    }, 500);

    setTimeout(function(){
      // Check URL after navigation
      ws.send(JSON.stringify({ id: 4, method: 'Runtime.evaluate', params: { expression: 'location.href' } }));
      ws.send(JSON.stringify({ id: 5, method: 'Runtime.evaluate', params: { expression: 'localStorage.getItem("agripulse_token")' } }));
    }, 3500);

    setTimeout(function(){
      console.log('injecting auth...');
      ws.send(JSON.stringify({ id: 6, method: 'Runtime.evaluate', params: {
        expression: 'localStorage.setItem("agripulse_token", "' + token + '"); localStorage.setItem("agripulse_farm", "6b0ecbb6d292ddc482e1b0b9"); localStorage.setItem("agripulse_lang", "en"); true;'
      }}));
    }, 4000);

    setTimeout(function(){
      console.log('navigating to dashboard...');
      ws.send(JSON.stringify({ id: 7, method: 'Page.navigate', params: { url: 'http://localhost:5173/' } }));
    }, 4500);

    setTimeout(function(){
      console.log('capturing screenshot...');
      ws.send(JSON.stringify({ id: 8, method: 'Page.captureScreenshot', params: { format: 'png', fromSurface: true } }));
    }, 7000);

    ws.on('message', function(data){
      try {
        var msg = JSON.parse(data);
        if (msg.id === 2 || msg.id === 4 || msg.id === 5) {
          console.log('eval id=' + msg.id + ':', JSON.stringify(msg.result ? msg.result.result : msg.result).substring(0, 200));
        } else if (msg.id === 6) {
          console.log('auth inject result:', JSON.stringify(msg.result ? msg.result.result : msg.result).substring(0, 100));
        } else if (msg.method === 'Page.frameNavigated') {
          console.log('frameNavigated to:', msg.params.frame.url);
        } else if (msg.method === 'Page.loadEventFired') {
          console.log('PAGE LOADED at:', msg.params.timestamp);
        }
        if (msg.id === 8 && msg.result && msg.result.data) {
          console.log('SCREENSHOT! base64 len:', msg.result.data.length);
          var png = Buffer.from(msg.result.data, 'base64');
          console.log('PNG bytes:', png.length);
          var fs = require('fs');
          fs.writeFileSync('agripulse/screenshots/test-screenshot.png', png);
          console.log('saved test-screenshot.png');
        }
      } catch(e){}
    });
  });
  ws.on('error', function(e){ console.log('ws error:', e.message); });
  ws.on('close', function(){ console.log('ws closed'); });
}).catch(function(e){ console.error('error:', e.message); });
setTimeout(function(){ console.log('ending after 20s'); }, 20000);
