import os
import sys
import time
import json
import argparse
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv


def read_env() -> None:
	load_dotenv(override=False)


def get_db_connection() -> psycopg2.extensions.connection:
	conn = psycopg2.connect(
		host=os.getenv("PGHOST", "localhost"),
		port=int(os.getenv("PGPORT", "5432")),
		database=os.getenv("PGDATABASE", "your_db"),
		user=os.getenv("PGUSER", "postgres"),
		password=os.getenv("PGPASSWORD", ""),
	)
	conn.autocommit = False
	return conn


def get_solr_base_url() -> str:
	base = os.getenv("SOLR_BASE_URL", "http://localhost:8983")
	return base.rstrip("/")


def get_solr_collection() -> str:
	collection = os.getenv("SOLR_COLLECTION", "your_collection")
	return collection


def get_checkpoint_file(default_path: str) -> str:
	return os.getenv("CHECKPOINT_FILE", default_path)


def load_checkpoint(path: str) -> Optional[int]:
	try:
		with open(path, "r", encoding="utf-8") as f:
			data = json.load(f)
			value = data.get("last_id")
			if isinstance(value, int):
				return value
			if isinstance(value, str) and value.isdigit():
				return int(value)
			return None
	except FileNotFoundError:
		return None
	except Exception:
		return None


def save_checkpoint(path: str, last_id: int) -> None:
	try:
		dirname = os.path.dirname(path)
		if dirname and not os.path.exists(dirname):
			os.makedirs(dirname, exist_ok=True)
		with open(path, "w", encoding="utf-8") as f:
			json.dump({"last_id": last_id}, f)
	except Exception as e:
		print(f"Warning: failed to save checkpoint to {path}: {e}")


def solr_request(method: str, path: str, **kwargs: Any) -> requests.Response:
	url = f"{get_solr_base_url()}{path}"
	resp = requests.request(method=method, url=url, timeout=30, **kwargs)
	if not resp.ok:
		raise RuntimeError(f"Solr error {resp.status_code}: {resp.text}")
	return resp


def ensure_schema() -> None:
	collection = get_solr_collection()
	# Fetch existing fields
	resp = solr_request("GET", f"/solr/{collection}/schema/fields")
	fields_info = resp.json()
	existing = {f["name"] for f in fields_info.get("fields", [])}

	# Desired fields
	desired: List[Dict[str, Any]] = [
		{"name": "id", "type": "string", "stored": True, "indexed": True, "required": True},
		{"name": "title", "type": "text_general", "stored": True, "indexed": True},
		{"name": "content", "type": "text_general", "stored": True, "indexed": True},
		{"name": "url", "type": "string", "stored": True, "indexed": True},
		{"name": "media", "type": "string", "stored": True, "indexed": True},
	]

	to_add = [f for f in desired if f["name"] not in existing]
	if not to_add:
		print("Schema fields already present; no changes.")
		return

	print(f"Adding missing fields: {[f['name'] for f in to_add]}")
	payload = {"add-field": to_add}
	solr_request("POST", f"/solr/{collection}/schema", json=payload)
	print("Schema update complete.")


def delete_all_docs() -> None:
	collection = get_solr_collection()
	print("Deleting all documents in collection (q=*:*).")
	payload = {"delete": {"query": "*:*"}}
	solr_request("POST", f"/solr/{collection}/update", json=payload)
	solr_request("GET", f"/solr/{collection}/update", params={"commit": "true"})
	print("All documents deleted and committed.")


def fetch_rows(
	conn: psycopg2.extensions.connection,
	since_id: Optional[int],
	limit: Optional[int],
	batch_size: int,
) -> Iterable[List[Dict[str, Any]]]:
	with conn.cursor(name="news_raw_cursor", cursor_factory=psycopg2.extras.DictCursor) as cur:
		# Build query dynamically to allow server-side cursor and parameters
		params: Tuple[Any, ...] = tuple()
		base_query = "SELECT id, title, content, url, media FROM news_raw"
		if since_id is not None:
			base_query += " WHERE id > %s"
			params = (since_id,)
		base_query += " ORDER BY id ASC"
		if limit is not None and limit >= 0:
			base_query += f" LIMIT {limit}"
		cur.itersize = batch_size
		cur.execute(base_query, params)
		while True:
			rows = cur.fetchmany(batch_size)
			if not rows:
				break
			yield [dict(r) for r in rows]


def to_solr_docs(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Optional[int]]:
	docs: List[Dict[str, Any]] = []
	max_id: Optional[int] = None
	for r in rows:
		# Convert id to string for Solr uniqueKey compatibility
		row_id = r.get("id")
		if row_id is not None:
			try:
				row_id_int = int(row_id)
			except Exception:
				row_id_int = None
			if row_id_int is not None:
				if max_id is None or row_id_int > max_id:
					max_id = row_id_int
		doc = {
			"id": str(row_id) if row_id is not None else None,
			"title": r.get("title"),
			"content": r.get("content"),
			"url": r.get("url"),
			"media": r.get("media"),
		}
		# Drop None id rows
		if doc["id"] is None:
			continue
		docs.append(doc)
	return docs, max_id


def post_docs(docs: List[Dict[str, Any]], commit_within_ms: Optional[int]) -> None:
	if not docs:
		return
	collection = get_solr_collection()
	params = {}
	if commit_within_ms is not None and commit_within_ms > 0:
		params["commitWithin"] = str(commit_within_ms)
	resp = solr_request("POST", f"/solr/{collection}/update", json=docs, params=params)
	_ = resp.json()


def final_commit() -> None:
	collection = get_solr_collection()
	solr_request("GET", f"/solr/{collection}/update", params={"commit": "true"})


def run_once(conn: psycopg2.extensions.connection, since_id: Optional[int], limit: Optional[int], batch_size: int, commit_within: Optional[int], checkpoint_path: Optional[str]) -> Tuple[int, Optional[int]]:
	imported = 0
	largest_id_seen: Optional[int] = None
	for rows in fetch_rows(conn, since_id=since_id, limit=limit, batch_size=batch_size):
		docs, max_id = to_solr_docs(rows)
		post_docs(docs, commit_within_ms=commit_within)
		imported += len(docs)
		if max_id is not None:
			if largest_id_seen is None or max_id > largest_id_seen:
				largest_id_seen = max_id
		print(f"Imported {imported} docs so far...")
	conn.commit()
	final_commit()
	if checkpoint_path is not None and largest_id_seen is not None:
		save_checkpoint(checkpoint_path, largest_id_seen)
	return imported, largest_id_seen


def main() -> None:
	parser = argparse.ArgumentParser(description="Import PostgreSQL your_db.your_table to Solr 9.x")
	parser.add_argument("--batch-size", type=int, default=1000)
	parser.add_argument("--limit", type=int, default=None)
	parser.add_argument("--offset", type=int, default=0, help="Deprecated; ignored when using incremental mode")
	parser.add_argument("--commit-within", type=int, default=5000)
	parser.add_argument("--setup-schema", action="store_true")
	parser.add_argument("--truncate", action="store_true")
	parser.add_argument("--since-id", type=int, default=None, help="Start from id > since-id (overrides checkpoint)")
	parser.add_argument("--interval-minutes", type=int, default=0, help="If >0, run in polling mode with this interval")
	parser.add_argument("--checkpoint-file", type=str, default=None, help="Path to checkpoint file (stores last_id)")
	args = parser.parse_args()

	read_env()

	if args.setup_schema:
		try:
			ensure_schema()
		except Exception as e:
			print(f"Schema setup failed: {e}")
			sys.exit(1)

	if args.truncate:
		try:
			delete_all_docs()
		except Exception as e:
			print(f"Truncate failed: {e}")
			sys.exit(1)

	checkpoint_path = args.checkpoint_file or get_checkpoint_file("checkpoint.json")
	start_since_id: Optional[int] = None
	if args.since_id is not None:
		start_since_id = args.since_id
	else:
		start_since_id = load_checkpoint(checkpoint_path)

	if args.interval_minutes and args.interval_minutes > 0:
		# Daemon/polling mode
		interval_sec = max(1, args.interval_minutes * 60)
		print(f"Starting polling mode every {args.interval_minutes} minute(s); checkpoint: {checkpoint_path}; since_id: {start_since_id}")
		while True:
			conn = None
			try:
				conn = get_db_connection()
				count, last_id = run_once(
					conn,
					since_id=start_since_id,
					limit=args.limit,
					batch_size=args.batch_size,
					commit_within=args.commit_within,
					checkpoint_path=checkpoint_path,
				)
				if last_id is not None:
					start_since_id = last_id
				print(f"Cycle complete. Imported {count} docs. Next start id > {start_since_id}.")
			except Exception as e:
				print(f"Cycle failed: {e}")
			finally:
				if conn is not None:
					conn.close()
			print(f"Sleeping {interval_sec} seconds...")
			time.sleep(interval_sec)
	else:
		# One-shot mode
		conn = None
		start_time = time.time()
		try:
			conn = get_db_connection()
			imported, last_id = run_once(
				conn,
				since_id=start_since_id,
				limit=args.limit,
				batch_size=args.batch_size,
				commit_within=args.commit_within,
				checkpoint_path=checkpoint_path,
			)
			elapsed = time.time() - start_time
			print(f"Done. Imported {imported} docs in {elapsed:.2f}s")
		except Exception as e:
			if conn is not None:
				conn.rollback()
			print(f"Import failed: {e}")
			sys.exit(1)
		finally:
			if conn is not None:
				conn.close()


if __name__ == "__main__":
	main()
