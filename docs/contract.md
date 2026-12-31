# Batch Lineage Lab · local v1 contract
A synthetic textile mill traces suspect dyed yarn through split rolls and blended lots to dispatch. One homogeneous kg base unit. Help a junior engineer demonstrate graph traversal, exact inventory and concurrency in a 90-second incident rehearsal. Exclude real data, safety use, public writes, ERP, notifications and conversion.
## API
JSON same origin, /api prefix. GET /state permits anonymous read-only main mill, or session's workspace. POST /login {user,password} with user controller (all roles including clerk and investigator), clerk (receive,transform,move), auditor (read only), other (controller in separate tenant). Password from DEMO_PASSWORD env, only local with APP_ENV=local or test. POST /logout {}. All POSTs require Origin matching APP_ORIGIN e.g. http://127.0.0.1:8000. Mutations other than login require X-CSRF-Token from state. All business writes require Idempotency-Key UUID. Successful POSTs return GET state shape, or {ok:true} (client always refreshes). Errors {code,message,request_id}, 409 for conflicts, 422 for invalid inputs, 401/403 auth.
- POST /receipts {lot,name,location,qty}
- POST /transformations {inputs:[{lot,qty}],outputs:[{lot,name,qty}],location}. One to many or many to one, new lots only.
- POST /movements {lot,qty,src,dst}. DISPATCH is external terminal location, shipping only. 
- POST /recalls {lot,reason} -> DRAFT. POST /recalls/{id}/preview {} also re-preview. POST /recalls/{id}/cancel {} draft or preview. POST /recalls/{id}/confirm {lineage_version,stock_version} from preview.
- POST /recalls/{id}/dispositions {lot,location,qty,kind} where kind RETURN from DISPATCH to MILL (location DISPATCH) or DISPOSE from internal quarantine. POST /recalls/{id}/close {}.
## State types
All keys below required, [] allowed. Case.id string. All quantities integer kg, versions integer. UTC ISO timestamps. History newest first.
```
{user:string|null,role:"controller"|"clerk"|"auditor"|null,csrf:string|null,lineage_version:number,stock_version:number,
 locations:string[], lots:[{lot:string,name:string}], edges:[{parent:string,child:string,qty:number}],
 balances:[{lot:string,location:string,available:number,held:number}],
 cases:[{id:string,lot:string,reason:string,status:"DRAFT"|"PREVIEWED"|"CANCELLED"|"QUARANTINED"|"RECONCILING"|"CLOSED",lineage_version:number,stock_version:number,scope:string[],targets:[{lot:string,location:string,qty:number}]}],
 movements:[{action:string,lot:string,src:string|null,dst:string|null,qty:number,at:string}],
 audit:[{action:string,user:string,detail:string,at:string}],reconciled:boolean}
```
Targets immutable preview quantities incl DISPATCH. Held at DISPATCH means pending return. locations MILL, DEPOT, DISPATCH. Fixture lot codes and names in main: YN-042 Indigo yarn 600 received at MILL split into DY-101 Warp roll 360 and DY-102 Weft roll 240. YN-043 Cotton yarn 120 + DY-102 240 => MX-201 Twill blend 360. DY-101 => RB-301 Denim roll A 200, RB-302 Denim roll B 160. Transfer RB-301 200 to DEPOT, ship RB-302 160 to DISPATCH. No seed cases. Codes uppercase alnum and hyphen 2–20. Bound scenario and request sizes. 
## ADR and acceptance
Use explicit parameterized psycopg and numbered SQL migrations for reviewable locking instead of hiding row order behind an ORM. Lock workspace then balances by lot/location on all writes. Versions cover graph AND stock position. Recompute scope in transaction. Stable snapshot reads. No overlap, no movement through quarantined lots. Closed scope remains historical. Composite tenant keys, idempotency bound to actor and exact command, append-only ledger, opaque sessions with expiry and Argon2id password verification. No client authority. Verify orphan failures roll back, cross-workspace IDs denied, wrong role/CSRF/origin/session rejected, cycles and negative or inflated quantities rejected, independent DAG oracle and ledger conservation, race both ways, stale scope after transfer, exactly one replay, held returns bounded, early close blocked. See PRD for cases.

A re-preview replaces targets explicitly. The UI compares a stale snapshot with current positions and disables confirmation until refreshed. DISPATCH held kg are pending return, never counted as physically recovered. The initial 720 kg exposure comprises 560 kg on site plus 160 kg at dispatch.
