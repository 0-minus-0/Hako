/*
 * Hako RPC client (client side of hako.py).
 *
 * Talks JSON-RPC over a long-lived Quickshell.Io.Process' stdin/stdout:
 *   write   -> {"id": n, "method": "...", "params": {...}}\n
 *   stdout  -> {"id": n, "result": ...}\n  |  {"id": n, "error": {...}}\n
 *
 * Stdlib-only backend: ["/usr/bin/python3", "<pluginDir>/hako.py"].
 *
 * NOTE: no `.pragma library` — each importing component gets its own state and
 * its own bridge process, so the bar widget and the overlay don't fight over
 * one shared `_process`.
 */

var _process = null
var _queue = []
var _pending = {}          // id (string) -> function(err, result)
var _uid = 0
var _started = false
var _startCommand = []
var _booting = false

function configure(command) {
  _startCommand = command || []
}

function attach(process) {
  _process = process
}

function isReady() {
  return !!_process
}

function boot() {
  if (!_process || _started || _booting) return
  if (_startCommand.length === 0) return
  _booting = true
  try {
    _process.stdinEnabled = true
    _process.command = _startCommand
    var last = String(_startCommand[_startCommand.length - 1])
    _process.workingDirectory = last.indexOf("/") >= 0 ? last.substring(0, last.lastIndexOf("/")) : "."
    _process.running = true
  } catch (err) {
    _booting = false
  }
}

function onStarted() {
  _started = true
  _booting = false
  var queue = _queue
  _queue = []
  for (var i = 0; i < queue.length; i++) {
    try { _process.write(queue[i]) } catch (err) {}
  }
}

function onFailed(message) {
  var pending = _pending
  _pending = {}
  _queue = []
  for (var id in pending) {
    if (typeof pending[id] === "function") pending[id](message || "bridge failed", null)
  }
}

function onExited(code) {
  _started = false
  _booting = false
  onFailed("bridge exited with code " + code)
}

function call(method, params, cb) {
  if (!_process) {
    if (cb) cb("bridge process not attached", null)
    return
  }
  if (!_started) boot()
  _uid += 1
  var id = String(_uid)
  if (typeof cb === "function") _pending[id] = cb
  var line = JSON.stringify({ id: id, method: method, params: params || {} }) + "\n"
  if (_started) {
    try { _process.write(line) } catch (err) { onFailed(String(err)) }
  } else {
    _queue.push(line)
  }
}

function handleLine(line) {
  var text = String(line || "").trim()
  if (text === "") return
  var msg = null
  try { msg = JSON.parse(text) } catch (err) { return }
  if (!msg || msg.id === undefined || msg.id === null) return
  var id = String(msg.id)
  var cb = _pending[id]
  if (typeof cb !== "function") return
  delete _pending[id]
  if (msg.error) cb(msg.error.message || "hako error", null)
  else cb(null, msg.result)
}
