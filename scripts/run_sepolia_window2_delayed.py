"""Run the already-authorized second Sepolia window after its six-hour interval."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
from urllib.parse import urlsplit

from web3 import Web3
from sepolia_latency import run_window


class PacedProvider(Web3.HTTPProvider):
    # Match the request pacing used for the first PublicNode window.
    def make_request(self, method, params):
        time.sleep(0.7)
        return super().make_request(method, params)


def update(path, status, **fields):
    path.write_text(json.dumps({'status': status, 'updated_at': datetime.now(timezone.utc).isoformat(), **fields},
                               indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--accounts', type=Path, required=True)
    parser.add_argument('--rpc', required=True)
    args = parser.parse_args()
    status_file = args.output / 'window-2-status.json'
    try:
        first = json.loads((args.output / 'window-1/summary.json').read_text(encoding='utf-8'))
        registry = json.loads((args.output / 'registry.json').read_text(encoding='utf-8'))
        provider = urlsplit(args.rpc)
        if provider.scheme != 'https' or provider.hostname != registry['provider']:
            raise ValueError('Use the same HTTPS provider as the first window')
        accounts = json.loads(args.accounts.read_text(encoding='utf-8'))
        w3 = Web3(PacedProvider(args.rpc, request_kwargs={'timeout': 15}))
        admin = w3.eth.account.from_key(accounts['admin']['key'])
        writer = w3.eth.account.from_key(accounts['writer']['key'])
        if admin.address != registry['admin'] or writer.address != registry['writer']:
            raise ValueError('Accounts do not match the first window')
        earliest = datetime.fromisoformat(first['finished_at']) + timedelta(hours=6)
        update(status_file, 'WAITING', earliest_start_utc=earliest.isoformat())
        while (remaining := (earliest - datetime.now(timezone.utc)).total_seconds()) > 0:
            time.sleep(min(60, remaining))
        update(status_file, 'RUNNING')
        run_window(w3, admin, writer, registry['fees_wei'], args.output, 2, provider.hostname)
        update(status_file, 'COMPLETE')
    except Exception as error:
        update(status_file, 'FAILED', error_type=type(error).__name__, message=str(error)[:500])
        raise


if __name__ == '__main__':
    main()
