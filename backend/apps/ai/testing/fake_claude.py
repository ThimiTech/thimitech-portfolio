#!/usr/bin/env python3
"""Stands in for the `claude` CLI in tests: speaks stream-json, echoes each user message, never calls a model."""
import json
import os
import sys
import uuid

args = sys.argv[1:]
if args[:1] == ['--version']:
    print('9.9.9 (Claude Code, fake)')
    sys.exit(0)
if args[:2] == ['auth', 'status']:
    print(json.dumps({'loggedIn': True, 'authMethod': 'claude.ai', 'subscriptionType': 'max', 'email': 'ops@example.test'}))
    sys.exit(0)

log = os.environ.get('FAKE_CLAUDE_LOG')
if log:
    with open(log, 'a') as f:
        f.write(json.dumps(args) + '\n')
session = args[args.index('--session-id') + 1] if '--session-id' in args else args[args.index('--resume') + 1]


def out(msg):
    sys.stdout.write(json.dumps(msg) + '\n')
    sys.stdout.flush()


out({'type': 'system', 'subtype': 'init', 'session_id': session, 'model': 'fake-model', 'tools': []})
turns = 0
for line in sys.stdin:
    msg = json.loads(line)
    text = msg['message']['content']
    turns += 1
    mid = f'msg_{uuid.uuid4().hex[:8]}'
    out({'type': 'stream_event', 'event': {'type': 'message_start', 'message': {'id': mid}}})
    out({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'echo: '}}})
    out({'type': 'assistant', 'message': {'id': mid, 'content': [
        {'type': 'tool_use', 'id': 'toolu_1', 'name': 'mcp__thimi__get_task', 'input': {}}]}})
    out({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'toolu_1', 'content': [{'type': 'text', 'text': 'ok'}]}]}})
    out({'type': 'assistant', 'message': {'id': mid, 'content': [{'type': 'text', 'text': f'echo: {text[:60]}'}]}})
    out({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed', 'unifiedWindows': {'five_hour': {'utilization': 0.25}}}})
    out({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': f'echo: {text[:60]}', 'num_turns': 1,
         'total_cost_usd': 0.0123, 'session_id': session})
