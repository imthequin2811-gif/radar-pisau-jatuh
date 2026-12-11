import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import process from "node:process";

const ROOT = "tqqq-r03-artifacts";
const sha256 = (b) => crypto.createHash("sha256").update(b).digest("hex");
const readJson = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));
const checks = [];
const add = (name, ok, detail = "") => checks.push({name, status: ok ? "PASS" : "FAIL", detail});
const safePath = (p) => typeof p === "string" && !path.isAbsolute(p) && !p.split(/[\\/]+/).includes("..");

function allowedRequest(urlText, queryPairs) {
  const u = new URL(urlText);
  if (u.protocol !== "https:" || u.hostname !== "www.okx.com" || u.port !== "" || u.pathname !== "/api/v5/public/instruments") return false;
  const actual = [...u.searchParams.entries()];
  const exact = JSON.stringify(actual) === JSON.stringify([["instType","SPOT"],["instId","XTQQQ-USDT"]]);
  const full = JSON.stringify(actual) === JSON.stringify([["instType","SPOT"]]);
  return (exact || full) && JSON.stringify(queryPairs) === JSON.stringify(actual);
}

function verifyReceipts() {
  const ledger = readJson("TQQQ_STEP05_R03_RECEIPT_LEDGER.json");
  const evidence = readJson("TQQQ_STEP05_R03_INSTRUMENT_EVIDENCE.json");
  const checkpoint = readJson("TQQQ_STEP05_R03_CHECKPOINT_LATEST.json");
  const previous = readJson("TQQQ_STEP05_R03_PREVIOUS_POINTER.json");
  add("receipt_ledger_request_count", ledger.requests.length === ledger.request_count && ledger.request_count >= 1);
  add("provider_scope_okx_only", ledger.provider === "OKX" && ledger.requests.every(r => r.provider === "OKX"));
  add("only_get_metadata_endpoint", ledger.requests.every(r => r.method === "GET" && allowedRequest(r.request_url, r.request_query)));
  add("redirect_policy_deny", ledger.requests.every(r => r.redirect_policy === "DENY_ALL_REDIRECTS"));
  add("no_market_data_or_orders", ledger.market_data_endpoint_calls === 0 && ledger.order_endpoint_calls === 0);
  add("parent_checkpoint_pinned", checkpoint.parent.checkpoint_sha256 === "c22498e3d29ad43fa326ca426dbd336df225c015b5aa1e55b0d6bafde3f8ec39");
  add("previous_pointer_pinned", previous.previous_checkpoint_sha256 === checkpoint.parent.checkpoint_sha256);
  add("immutable_locks_preserved", checkpoint.preserved["4D"] === "DISABLED" &&
      JSON.stringify(checkpoint.preserved.active_timeframes) === JSON.stringify(["3D","6D","12D","18D","36D","48D","96D"]) &&
      checkpoint.preserved.LAB17 === "READ_ONLY" && checkpoint.preserved.LAB22 === "HOLD" &&
      checkpoint.preserved.R104 === "PRESERVE" && checkpoint.preserved.R105 === "QUARANTINE" &&
      checkpoint.preserved.MPE_Phase_2 === "LOCKED" && checkpoint.preserved.Node_Memory_Resolver === "HOLD" &&
      checkpoint.preserved.STEP10_06 === "BLOCKED_UNVERIFIED" && checkpoint.preserved.R23_S00 === "HOLD" &&
      checkpoint.preserved.live_off === true && checkpoint.preserved.paper_only === true &&
      checkpoint.canonical_MI_modified === false && checkpoint.Radar_modified === false &&
      checkpoint.production_eligibility === "BLOCKED");
  add("cmc_mapping_and_lineage_preserved", checkpoint.cmc_actual_rwa_id === "NULL_UNCHANGED" &&
      checkpoint.bybit_coingecko_lineage === "SINGLE_LINEAGE");

  let rawOk = true;
  for (const r of ledger.requests) {
    if (r.raw_file) {
      if (!safePath(r.raw_file) || !fs.existsSync(r.raw_file)) { rawOk = false; continue; }
      const b = fs.readFileSync(r.raw_file);
      if (b.length !== r.raw_body_bytes || sha256(b) !== r.raw_sha256 || !r.raw_body_complete) rawOk = false;
    } else if (r.http_status !== null || r.raw_sha256 !== null || r.raw_body_bytes !== null) {
      rawOk = false;
    }
  }
  add("raw_bytes_sha256_readback", rawOk);
  add("instrument_evidence_linked", evidence.requested_instrument === "XTQQQ-USDT" &&
      evidence.identity_status === checkpoint.actual_probe.identity_status);

  const failed = checks.filter(x => x.status !== "PASS");
  const result = {
    id: "TQQQ_STEP05_R03_NODE_INDEPENDENT_VALIDATION",
    status: failed.length ? "FAIL" : "PASS",
    passed: checks.length - failed.length,
    failed: failed.length,
    checks,
    identity_status: evidence.identity_status,
    raw_receipts: ledger.raw_provider_receipts,
    validated_at_utc: new Date().toISOString()
  };
  fs.writeFileSync(path.join(ROOT, "NODE_INDEPENDENT_VALIDATION.json"), JSON.stringify(result, null, 2) + "\n");
  console.log(JSON.stringify(result, null, 2));
  return failed.length === 0;
}

function verifyFinalManifest() {
  const manifest = readJson("TQQQ_STEP05_R03_SHA256SUMS.json");
  const failures = [];
  let verified = 0;
  for (const [rel, expected] of Object.entries(manifest.files || {})) {
    if (!safePath(rel)) { failures.push("unsafe path " + rel); continue; }
    const full = path.join(ROOT, rel);
    if (!fs.existsSync(full)) { failures.push("missing " + rel); continue; }
    const b = fs.readFileSync(full);
    if (b.length !== expected.bytes || sha256(b) !== expected.sha256) failures.push("hash/bytes mismatch " + rel);
    else verified++;
  }
  const checkpoint = readJson("TQQQ_STEP05_R03_CHECKPOINT_LATEST.json");
  const node = readJson("NODE_INDEPENDENT_VALIDATION.json");
  const ok = failures.length === 0 &&
    checkpoint.validation.node_independent_validation === node.status &&
    checkpoint.parent.checkpoint_sha256 === "c22498e3d29ad43fa326ca426dbd336df225c015b5aa1e55b0d6bafde3f8ec39";
  const result = {status: ok ? "PASS" : "FAIL", verified_files: verified, failures,
    node_independent_validation: node.status, final_manifest_sha256: sha256(fs.readFileSync(path.join(ROOT, "TQQQ_STEP05_R03_SHA256SUMS.json")))};
  console.log(JSON.stringify(result, null, 2));
  return ok;
}

const finalMode = process.argv.includes("--verify-final");
const ok = finalMode ? verifyFinalManifest() : verifyReceipts();
process.exit(ok ? 0 : 1);
