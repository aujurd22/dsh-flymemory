#!/usr/bin/env node
/**
 * dsh-flymemory CLI — inspect, start, stop and debug the memory service that
 * the DSH plugin uses. Cross-platform, dependency-free.
 *
 *   dsh-flymemory status          what the plugin would use, and what is live
 *   dsh-flymemory start           start the service now (detached)
 *   dsh-flymemory stop            stop the service recorded in server.pid
 *   dsh-flymemory log [-n 40]     tail the engine logs
 *   dsh-flymemory doctor          check the interpreter, dependencies, paths
 *
 * The CLI never needs DSH to be running; the plugin starts the same service by
 * itself when the harness boots.
 */
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import {
  PACKAGE_NAME,
  PACKAGE_VERSION,
  compareVersions,
  describe,
  ensureService,
  probeEndpoint,
  probePython,
  readEffectiveEndpoint,
  readState,
  resolveOptions,
  stopEngine,
} from '../lib/index.js'
import { readMute, writeMute } from '../lib/context.js'

const argv = process.argv.slice(2)
const command = (argv[0] || 'status').toLowerCase()
const flag = (name, fallback = undefined) => {
  const index = argv.indexOf(name)
  return index === -1 ? fallback : argv[index + 1]
}
const has = (name) => argv.includes(name)

const config = {}
if (flag('--port')) config.port = Number(flag('--port'))
if (flag('--host')) config.host = flag('--host')
if (flag('--data-dir')) config.dataDir = flag('--data-dir')
if (flag('--library')) config.libraryPath = flag('--library')
if (flag('--python')) config.pythonExe = flag('--python')

const options = resolveOptions(config)
const info = describe(config)
const log = {
  info: (message) => console.log(message),
  warn: (message) => console.warn(message),
}

const profileManifest = (() => {
  const dir = process.env.DSH_PROFILE_DIR
    || join(process.env.DSH_HOME || join(homedir(), '.dsh'), 'profiles', process.env.DSH_PROFILE || 'desktop')
  return join(dir, 'package.json')
})()

const megabytes = (path) => {
  try {
    return `${(statSync(path).size / 1024 / 1024).toFixed(1)} MB`
  } catch {
    return '—'
  }
}

const tail = (path, lines) => {
  try {
    const content = readFileSync(path, 'utf8').split(/\r?\n/)
    return content.slice(Math.max(0, content.length - lines - 1)).join('\n').trimEnd()
  } catch {
    return ''
  }
}

async function status() {
  // A profile patch may point the plugin somewhere other than this module's
  // defaults. `state.json` (written on every activation) and the generated hook
  // config are the records of what actually won; prefer them over the defaults.
  const state = readState(info.dataDir)
  const endpoint = state?.endpoint || readEffectiveEndpoint(info.dataDir) || info.url
  const library = state?.libraryPath || info.libraryPath
  const libraryExists = existsSync(library)
  const overridden = Boolean(state && (endpoint !== info.url || library !== info.libraryPath))

  console.log('dsh-flymemory status')
  console.log(`  version         ${PACKAGE_VERSION}   (run \`dsh-flymemory version\` to compare with npm)`)
  console.log(`  endpoint        ${endpoint}`)
  if (overridden) {
    console.log(`                  resolved by the running plugin; this checkout's default is ${info.url}`)
    console.log('                  (a profile patch override is in effect)')
  } else if (!state && !readEffectiveEndpoint(info.dataDir)) {
    console.log('                  no state.json or hooks.json yet — the plugin has not activated against this data dir')
  }
  console.log(`  data dir        ${info.dataDir}`)
  console.log(`  library         ${library}  ${libraryExists ? `[${megabytes(library)}]` : '[not created yet]'}`)
  console.log(`  interpreter     ${info.pythonExe || 'NOT FOUND'}${info.pythonExe ? (info.pythonVerified ? '  (sentence_transformers available)' : '  (sentence_transformers NOT found)') : ''}`)
  console.log(`  engine script   ${info.scriptExists ? info.scriptPath : `MISSING (${info.scriptPath})`}`)
  console.log(`  hooks config    ${existsSync(info.hooksConfigPath) ? info.hooksConfigPath : 'not written yet'}`)
  const mute = readMute(info.dataDir)
  console.log(`  working ctx     ${mute
    ? `MUTED for ${mute.min} more min (until ${new Date(mute.until).toLocaleString()}) — run \`dsh-flymemory mute off\``
    : 'active — bounded pointer index, published per request'}`)
  console.log(`  use_gate        ${existsSync(join(info.dataDir, 'usegate.jsonl')) ? join(info.dataDir, 'usegate.jsonl') : 'no ledger yet'}`)

  if (existsSync(profileManifest)) {
    try {
      const manifest = JSON.parse(readFileSync(profileManifest, 'utf8'))
      const bundles = manifest?.dsh?.profile?.bundles || []
      const selected = bundles.includes('dsh-flymemory')
      console.log(`  profile         ${profileManifest}`)
      console.log(`  bundle selected ${selected ? 'yes' : 'NO'}${manifest?.dependencies?.['dsh-flymemory'] ? `  (${manifest.dependencies['dsh-flymemory']})` : ''}`)
    } catch (error) {
      console.log(`  profile         unreadable: ${String(error)}`)
    }
  } else {
    console.log(`  profile         no manifest at ${profileManifest} (DSH may be running without a profile)`)
  }

  const live = await probeEndpoint(endpoint, 4000)
  if (live.ok) {
    console.log(`  live service     yes — ${live.tools.length} tools`)
  } else {
    console.log(`  live service     no (${live.error})`)
    console.log('                  the plugin starts it during DSH boot; run `dsh-flymemory start` to start it now')
  }
  process.exit(0)
}

async function start() {
  const outcome = await ensureService(options, log)
  if (outcome.mode === 'unavailable' || outcome.mode === 'occupied') {
    console.error(`\nnot started: ${outcome.reason}`)
    process.exit(1)
  }
  console.log(`\n${outcome.mode === 'reused' ? 'already running' : 'started'} at ${outcome.url}${outcome.tools.length ? ` — ${outcome.tools.length} tools` : ''}`)
  if (outcome.logPath) console.log(`logs: ${outcome.logPath}`)
  process.exit(0)
}

function stop() {
  const pid = stopEngine(options)
  if (pid) console.log(`stopped engine pid ${pid}`)
  else console.log('no running engine recorded in server.pid (it may be served by another process)')
  process.exit(0)
}

function logCommand() {
  const lines = Number(flag('-n', flag('--lines', 40))) || 40
  const engine = tail(info.engineLogPath, lines)
  const server = tail(join(info.dataDir, 'server.log'), lines)
  if (!engine && !server) {
    console.log(`no logs under ${info.dataDir} yet`)
    process.exit(0)
  }
  if (engine) console.log(`--- ${info.engineLogPath} ---\n${engine}`)
  if (server) console.log(`--- ${join(info.dataDir, 'server.log')} ---\n${server}`)
  process.exit(0)
}

async function doctor() {
  console.log('dsh-flymemory doctor\n')
  const problems = []
  if (!info.pythonExe) problems.push('no Python interpreter found — set FLYMEMORY_PYTHON or the row\'s pythonExe')
  if (!info.scriptExists) problems.push(`engine script missing: ${info.scriptPath}`)
  console.log(`interpreter candidates tried:\n  ${info.pythonCandidates.join('\n  ') || '(none)'}`)
  if (info.pythonExe) {
    const probe = probePython(config)
    console.log(`\n${info.pythonExe}\n  import torch, sentence_transformers, mcp → ${probe.ok ? 'ok' : 'FAILED'}`)
    if (!probe.ok) {
      problems.push(`dependencies missing — ${probe.detail.split(/\r?\n/).slice(-1)[0] || 'see output above'}`)
      console.log(`  ${probe.detail.split(/\r?\n/).slice(-3).join('\n  ')}`)
      console.log('\n  install them with:')
      console.log(`    "${info.pythonExe}" -m pip install torch sentence-transformers "mcp>=1.30,<2" numpy`)
    }
  }
  // Probe the endpoint the plugin really uses: a profile patch may override
  // this checkout's own port, and the activation record names the winner.
  const state = readState(info.dataDir)
  const endpoint = state?.endpoint || readEffectiveEndpoint(info.dataDir) || info.url
  const library = state?.libraryPath || info.libraryPath
  const live = await probeEndpoint(endpoint, 4000)
  console.log(`\nendpoint: ${endpoint}${endpoint !== info.url ? '  (resolved by the plugin; a profile patch override is in effect)' : ''}`)
  console.log(`  ${live.ok ? `answers with ${live.tools.length} tools` : `not reachable (${live.error})`}`)
  if (live.ok && !live.tools.some((tool) => tool.startsWith('flymemory_'))) {
    problems.push('the port answers but publishes no flymemory_ tools — another program is using it')
  }
  console.log(`library: ${library}  ${existsSync(library) ? '' : '(not created yet)'}`)
  console.log(`\ndata dir: ${info.dataDir}`)
  if (problems.length === 0) {
    console.log('\nno problems found.')
    process.exit(0)
  }
  console.log(`\n${problems.length} problem(s):`)
  for (const problem of problems) console.log(`  - ${problem}`)
  process.exit(1)
}

/** `30m` / `2h` / `90s` / bare minutes -> milliseconds, or null when unparseable. */
function parseDuration(value) {
  if (!value) return 30 * 60 * 1000
  const match = String(value).trim().toLowerCase().match(/^(\d+(?:\.\d+)?)\s*(s|m|h|d)?$/)
  if (!match) return null
  const scale = { s: 1000, m: 60000, h: 3600000, d: 86400000 }[match[2] || 'm']
  return Number(match[1]) * scale
}

/** Silence the per-request working context without restarting the harness. */
function mute() {
  const argument = argv[1]
  if (argument === 'off' || argument === 'none' || argument === '0') {
    writeMute(options.dataDir, 0)
    console.log('working context unmuted')
    process.exit(0)
  }
  const duration = parseDuration(argument)
  if (duration === null) {
    console.error(`usage: dsh-flymemory mute [30m|2h|90s|off]   (got "${argument}")`)
    process.exit(2)
  }
  const until = Date.now() + duration
  const path = writeMute(options.dataDir, until)
  if (!path) {
    console.log('working context unmuted')
    process.exit(0)
  }
  console.log(`working context muted for ${Math.round(duration / 60000)} min (until ${new Date(until).toLocaleString()})`)
  console.log('capture and the memory tools keep working; only the per-request digest stops.')
  console.log(`state file: ${path}`)
  process.exit(0)
}

/**
 * use_gate report over `<dataDir>/usegate.jsonl`.
 *
 * Mirrors the upstream bench's numbers: distinct injected ids, how many were
 * used, the breakdown by kind, and the hottest ids.
 */
function ledger() {
  const path = join(info.dataDir, 'usegate.jsonl')
  const entries = new Map()
  try {
    for (const line of readFileSync(path, 'utf8').split(/\r?\n/)) {
      if (!line.trim()) continue
      let row
      try { row = JSON.parse(line) } catch { continue }
      if (!row || row.id === undefined) continue
      const key = `${row.session ?? 'unknown'}|${row.id}`
      const entry = entries.get(key) ?? { session: row.session ?? 'unknown', id: row.id, count: 0, events: new Set() }
      if (row.event === 'injected') entry.count += 1
      entry.events.add(row.event)
      entries.set(key, entry)
    }
  } catch {
    console.log('no ledger yet — the plugin writes it once pointers are injected')
    process.exit(0)
  }
  const rows = [...entries.values()]
  const used = rows.filter((row) => row.events.has('expanded') || row.events.has('recalled') || row.events.has('superseded'))
  const hot = new Map()
  for (const row of rows) hot.set(row.id, (hot.get(row.id) || 0) + row.count)
  const summary = {
    file: path,
    sessions: new Set(rows.map((row) => row.session)).size,
    injected: rows.length,
    used: used.length,
    useRate: rows.length === 0 ? 0 : Number((used.length / rows.length).toFixed(3)),
    expanded: rows.filter((row) => row.events.has('expanded')).length,
    recalled: rows.filter((row) => row.events.has('recalled')).length,
    superseded: rows.filter((row) => row.events.has('superseded')).length,
    hot: [...hot.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([id, count]) => ({ id, count })),
  }
  if (has('--json')) {
    console.log(JSON.stringify(summary, null, 2))
    process.exit(0)
  }
  console.log('dsh-flymemory use_gate ledger')
  console.log(`  file            ${summary.file}`)
  console.log(`  sessions        ${summary.sessions}`)
  console.log(`  injected ids    ${summary.injected}`)
  console.log(`  used            ${summary.used}  (rate ${(summary.useRate * 100).toFixed(1)}%)`)
  console.log(`    expanded      ${summary.expanded}`)
  console.log(`    re-called     ${summary.recalled}`)
  console.log(`    superseded    ${summary.superseded}`)
  if (summary.hot.length) console.log(`  hottest         ${summary.hot.map((hit) => `#${hit.id}x${hit.count}`).join(', ')}`)
  process.exit(0)
}

/**
 * Is there a newer published version?
 *
 * DSH never polls the registry, so this is the check a user runs after hearing
 * about a release. Fails soft: no network simply means "unknown".
 */
async function versionCommand() {
  const installed = PACKAGE_VERSION
  let latest = ''
  try {
    const response = await fetch(`https://registry.npmjs.org/${PACKAGE_NAME}`, {
      signal: AbortSignal.timeout(8000),
      headers: { accept: 'application/vnd.npm.install-v1+json' },
    })
    if (response.ok) {
      const body = await response.json()
      latest = String(body?.['dist-tags']?.latest || '')
    }
  } catch {
    /* offline or blocked registry */
  }
  const delta = latest ? compareVersions(latest, installed) : 0
  const status = !latest ? 'unknown' : delta > 0 ? 'behind' : delta < 0 ? 'ahead' : 'current'
  if (has('--json')) {
    console.log(JSON.stringify({ package: PACKAGE_NAME, installed, latest: latest || null, status }, null, 2))
    process.exit(0)
  }
  console.log(`${PACKAGE_NAME} ${installed}  (this copy)`)
  if (!latest) {
    console.log('published   unknown — registry unreachable (offline or blocked)')
    process.exit(0)
  }
  console.log(`published   ${latest}`)
  if (status === 'behind') {
    console.log('status      a newer version is available')
    console.log(`upgrade     dsh plugin --profile <your-profile> add ${PACKAGE_NAME}`)
  } else if (status === 'ahead') {
    console.log('status      this copy is newer than the published one (local build)')
  } else {
    console.log('status      up to date')
  }
  process.exit(0)
}

/** Idle-time consolidation ("dreaming"), delegated to python/dream.py. */
function dream() {
  const secretFile = join(info.dataDir, 'dream.json')
  const keyValue = flag('--set-key')
  if (keyValue) {
    // Providers are additive: `--set-key <k> --provider groq` appends groq, so a
    // later run can try several free endpoints in order.
    const provider = String(flag('--provider') || 'amd')
    let stored = { providers: [] }
    if (existsSync(secretFile)) {
      try { stored = JSON.parse(readFileSync(secretFile, 'utf8')) } catch { stored = { providers: [] } }
    }
    const providers = Array.isArray(stored.providers) ? stored.providers : []
    const without = providers.filter((entry) => entry.provider !== provider)
    without.push({ provider, apiKey: String(keyValue) })
    writeFileSync(secretFile, JSON.stringify({ providers: without }, null, 2) + '\n', { mode: 0o600 })
    console.log(`dream: ${provider} key stored in ${secretFile} (local only, outside the package)`)
    console.log(`       chain now: ${without.map((entry) => entry.provider).join(' -> ')}`)
    return
  }
  const state = readState(info.dataDir)
  const endpoint = state?.endpoint || readEffectiveEndpoint(info.dataDir) || info.url
  const library = state?.libraryPath || info.libraryPath
  if (!existsSync(library)) {
    console.error(`dream: library not found: ${library}`)
    process.exit(1)
  }
  const env = { ...process.env }
  const KEY_ENV = { amd: 'FLYMEMORY_DREAM_API_KEY', groq: 'GROQ_API_KEY', cerebras: 'CEREBRAS_API_KEY',
    nvidia: 'NVIDIA_API_KEY', openrouter: 'OPENROUTER_API_KEY', pollinations: 'POLLINATIONS_API_KEY' }
  // Keys live in one place: the harness credentials file. dream.json only decides
  // which providers to try, so a key is never duplicated into a second file.
  const harnessCredentials = join(homedir(), '.dsh', '.credentials.yaml')
  if (existsSync(harnessCredentials)) {
    try {
      // Only the keys dream can use: handing the child the whole credential store
      // (ACT, platform grants, every unrelated token) is what dsh.so finding #9
      // flagged. Anything else stays in the parent.
      const usable = new Set(Object.values(KEY_ENV))
      for (const line of readFileSync(harnessCredentials, 'utf8').split('\n')) {
        const match = line.match(/^\s*([A-Z0-9_]+):\s*(\S+)\s*$/)
        if (match && usable.has(match[1]) && !env[match[1]]) env[match[1]] = match[2]
      }
    } catch { /* unreadable credentials: fall back to the environment */ }
  }
  if (existsSync(secretFile)) {
    try {
      const stored = JSON.parse(readFileSync(secretFile, 'utf8'))
      const providers = Array.isArray(stored.providers) ? stored.providers : []
      const usable = []
      for (const entry of providers) {
        const envName = KEY_ENV[entry.provider]
        if (!envName) continue
        // A provider may carry its key inline (dream.json) or rely on the harness
        // credentials file; both land in env before this check.
        if (entry.apiKey && !env[envName]) env[envName] = String(entry.apiKey)
        if (!env[envName]) continue
        usable.push(entry.provider)
      }
      if (usable.length && !env.FLYMEMORY_DREAM_PROVIDERS) {
        env.FLYMEMORY_DREAM_PROVIDERS = usable.join(',')
      }
    } catch { /* ignore a corrupt local secret file */ }
  }
  if (!env.FLYMEMORY_DREAM_PROVIDERS
      && !Object.values(KEY_ENV).some((name) => env[name])) {
    console.error('dream: no key configured.')
    console.error('  one-time: dsh-flymemory dream --set-key <key> --provider groq|amd|cerebras|nvidia')
    console.error('  (providers are additive; the pass tries them in the order added)')
    process.exit(2)
  }
  const script = join(dirname(fileURLToPath(import.meta.url)), '..', 'python', 'dream.py')
  const args = [script, '--db', library, '--url', endpoint]
  for (const name of ['--window', '--min-turns', '--compartment', '--model',
    '--promote', '--shadow-dir', '--merge-limit', '--merge-min-sim',
    '--merge-pool', '--cluster-limit', '--cluster-min-sim', '--cluster-pool',
    '--reorg-buckets', '--reorg-per-bucket', '--reorg-days',
    '--components-buckets', '--components-per-bucket', '--components-per-entry-chars',
    '--components-path']) {
    const value = flag(name)
    if (value !== undefined) args.push(name, value)
  }
  if (has('--dry-run')) args.push('--dry-run')
  if (has('--shadow')) args.push('--shadow')
  if (has('--reorganize')) args.push('--reorganize')
  if (has('--reorganize-apply')) args.push('--reorganize-apply')
  if (has('--cluster')) args.push('--cluster')
  if (has('--cluster-apply')) args.push('--cluster-apply')
  if (has('--merge')) args.push('--merge')
  if (has('--merge-apply')) args.push('--merge-apply')
  if (has('--organize')) args.push('--organize')
  if (has('--organize-apply')) args.push('--organize-apply')
  if (has('--components')) args.push('--components')
  if (has('--components-apply')) args.push('--components-apply')
  const child = spawnSync(info.pythonExe || 'python', args, { stdio: 'inherit', env })
  process.exit(child.status ?? 1)
}

/** One MCP tools/call against the live service; returns its text. */
async function mcpTool(endpoint, name, args) {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }),
  })
  const raw = await response.text()
  let payload = raw
  for (const line of raw.split('\n')) {
    if (line.startsWith('data:')) { payload = line.slice(5).trim(); break }
  }
  const data = JSON.parse(payload)
  const content = data?.result?.content ?? []
  return (Array.isArray(content) ? content : []).map((part) => part.text ?? '').join('\n')
}

function liveEndpoint() {
  const state = readState(info.dataDir)
  return state?.endpoint || readEffectiveEndpoint(info.dataDir) || info.url
}

/** Scrub a credential out of one entry while keeping its audit trail. */
async function redact() {
  const id = Number(positional[0])
  if (!Number.isInteger(id)) {
    console.error('usage: dsh-flymemory redact <memory-id>')
    process.exit(2)
  }
  const text = await mcpTool(liveEndpoint(), 'flymemory_redact', { memory_id: id })
  console.log(text)
  process.exit(text.startsWith('[REDACTED]') ? 0 : 1)
}

/** Daily pass: mechanical cleanup, then one macro reading of the library. */
async function reorganize() {
  const text = await mcpTool(liveEndpoint(), 'flymemory_organize', { apply: has('--apply') })
  console.log(text)
  console.log('\n(reorganize runs the full macro pass through: dream --reorganize)')
}

/** Physically drop entries retired longer ago than the window (shrinks the file). */
async function vacuum() {
  const days = Number(flag('--older-than') || 30)
  const text = await mcpTool(liveEndpoint(), 'flymemory_vacuum',
    { older_than_days: days, apply: has('--apply') })
  console.log(text)
}

/** Housekeeping: retire what a newer entry has already replaced. */
async function organize() {
  const text = await mcpTool(liveEndpoint(), 'flymemory_organize',
    { apply: has('--apply'), limit: Number(flag('--limit') || 40) })
  console.log(text)
}

/** The derived "current truth" page (knowledge-representation layer). */
async function wiki() {
  const args = { limit: Number(flag('--limit') || 40) }
  const query = flag('--query')
  if (query !== undefined) args.query = query
  const compartment = flag('--compartment')
  if (compartment !== undefined) args.compartment = compartment
  const text = await mcpTool(liveEndpoint(), 'flymemory_wiki', args)
  const out = flag('--out')
  if (out !== undefined) {
    writeFileSync(out, text.endsWith('\n') ? text : text + '\n', 'utf8')
    console.log(`wiki written to ${out} (${text.split('\n').length} lines)`)
  } else {
    console.log(text)
  }
}

const commands = { status, start, stop, log: logCommand, doctor, mute, unmute: mute, ledger, version: versionCommand, dream, redact, wiki, organize, vacuum, reorganize }
const run = commands[command]
if (!run) {
  console.error(`unknown command "${command}"\n\nusage: dsh-flymemory [status|start|stop|log|doctor|mute|ledger|version] [--port N] [--data-dir DIR] [--python PATH]`)
  process.exit(2)
}
await run()
