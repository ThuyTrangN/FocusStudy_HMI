import test from "node:test";import assert from "node:assert/strict";
import {cameraUsed,measuredTime,historyParams,timelineSegments,csvFilename} from "./reportUi.js";
test("unknown camera remains distinct from false and measured time preserves subsecond data",()=>{
 assert.equal(cameraUsed({used:null}),"Chưa có thông tin");assert.equal(cameraUsed({used:false}),"Không sử dụng camera");assert.equal(cameraUsed({used:true}),"Đã sử dụng camera");assert.equal(measuredTime(null),"Chưa có dữ liệu");assert.equal(measuredTime(50),"dưới 1 giây");assert.equal(measuredTime(3661000),"1 giờ 1 phút 1 giây");
});
test("history sends date-only bounds with Vietnam zone and numbered paging",()=>{
 const p=historyParams({page:3,limit:5,q:"UI",from:"2026-12-12",to:"2026-12-12",status:"completed",asOf:"2026-12-12T10:00:00Z"});assert.equal(p.get("page"),"3");assert.equal(p.get("date_to"),"2026-12-12");assert.equal(p.get("tz"),"Asia/Ho_Chi_Minh");assert.equal(p.has("cursor"),false);
});
test("timeline retains gaps and ignores observational events; download filename cannot contain path",()=>{
 const report={started_at:"2026-12-12T00:00:00Z",as_of:"2026-12-12T00:10:00Z"};const rows=timelineSegments(report,[{id:"a",source:"sessions",type:"session_active",start:"2026-12-12T00:00:00Z",end:"2026-12-12T00:02:00Z"},{id:"b",source:"sessions",type:"session_break",start:"2026-12-12T00:05:00Z",end:"2026-12-12T00:10:00Z"},{id:"c",source:"vision",type:"gaze_away",start:report.started_at,end:report.as_of}]);assert.equal(rows.length,2);assert.equal(rows[0].width,20);assert.equal(rows[1].left,50);assert.equal(rows[1].width,50);assert.equal(csvFilename('attachment; filename="../../report.csv"','id'),"report.csv");assert.equal(csvFilename('attachment; filename="error.html"','id'),"focusstudy-id.csv");
});
