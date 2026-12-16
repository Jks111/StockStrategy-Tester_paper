// Keep the dashboard lifetime independent of strategy polls and background timers.
(() => {
  const token = document.currentScript.dataset.session;
  const quit = document.getElementById('quit-dashboard');
  const closed = document.getElementById('dashboard-closed');
  const channel = window.BroadcastChannel && new BroadcastChannel('quantlab-dashboard');
  const post = (action, signal) => fetch('/api/dashboard/' + action, {
    method: 'POST', signal, body: '{}',
    headers: {'Content-Type': 'application/json', 'X-Quantlab-Token': token}
  });
  let connection;

  function disconnect() {
    connection?.abort();
    connection = null;
  }

  function showClosed() {
    disconnect();
    if (typeof liveWorker !== 'undefined') liveWorker.setActive(false);
    if (!closed.open) closed.showModal();
  }
  closed.oncancel = event => event.preventDefault();
  if (channel) channel.onmessage = event => {
    if (event.data === 'quit') showClosed();
  };
  quit.hidden = false;
  quit.onclick = async () => {
    if (!window.confirm('Quit QuantLab for all tabs and stop both workers?\n\nExisting paper positions and submitted orders will remain at Alpaca.')) return;
    quit.disabled = true;
    try {
      const response = await post('quit');
      if (!response.ok) throw Error();
      channel?.postMessage('quit');
      showClosed();
    } catch {
      quit.disabled = false;
      window.alert('Could not confirm shutdown. Check the QuantLab terminal before restarting.');
    }
  };

  async function monitor(signal) {
    while (!signal.aborted) {
      try {
        const response = await post('session', signal);
        if (response.status === 403 || response.status === 503) {
          showClosed();
          return;
        }
        if (!response.ok) throw Error();
        if (response.headers.get('Content-Type')?.startsWith('application/json')) {
          document.getElementById('dashboard-lifetime').textContent =
            'Background mode is on. Use Quit QuantLab to stop the server and workers.';
          return;
        }
        const reader = response.body.getReader();
        while (!(await reader.read()).done) { /* discard connection checks */ }
      } catch {
        if (signal.aborted) return;
      }
      // Reconnect during the server's refresh grace period after a transient drop.
      await new Promise(resolve => setTimeout(resolve, 500));
    }
  }

  function connect() {
    if (connection || closed.open) return;
    connection = new AbortController();
    const {signal} = connection;
    // Share one stream across tabs to avoid exhausting browser HTTP connections.
    // Closing the owner releases the lock and the next open tab takes over.
    if (navigator.locks) {
      navigator.locks.request('quantlab-dashboard', {signal}, () => monitor(signal))
        .catch(() => { if (!signal.aborted) monitor(signal); });
    } else monitor(signal);
  }
  window.addEventListener('pagehide', disconnect);
  window.addEventListener('pageshow', connect);
  connect();
})();
