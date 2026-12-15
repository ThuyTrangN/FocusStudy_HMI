import test from "node:test";import assert from "node:assert/strict";
import {cameraUsed,measuredTime,historyParams,timelineSegments,csvFilename,xlsxFilename,compactTimeline,compactActivityItems} from "./reportUi.js";
test("unknown camera remains distinct from false and measured time preserves subsecond data",()=>{
 assert.equal(cameraUsed({used:null}),"Chưa có thông tin");assert.equal(cameraUsed({used:false}),"Không sử dụng camera");assert.equal(cameraUsed({used:true}),"Đã sử dụng camera");assert.equal(measuredTime(null),"Chưa có dữ liệu");assert.equal(measuredTime(50),"dưới 1 giây");assert.equal(measuredTime(3661000),"1 giờ 1 phút 1 giây");
});
test("history sends date-only bounds with Vietnam zone and numbered paging",()=>{
 const p=historyParams({page:3,limit:5,q:"UI",from:"2026-12-12",to:"2026-12-12",status:"completed",asOf:"2026-12-12T10:00:00Z"});assert.equal(p.get("page"),"3");assert.equal(p.get("date_to"),"2026-12-12");assert.equal(p.get("tz"),"Asia/Ho_Chi_Minh");assert.equal(p.has("cursor"),false);
});
test("timeline retains gaps and ignores observational events; download filename cannot contain path",()=>{
 const report={started_at:"2026-12-12T00:00:00Z",as_of:"2026-12-12T00:10:00Z"};const rows=timelineSegments(report,[{id:"a",source:"sessions",type:"session_active",start:"2026-12-12T00:00:00Z",end:"2026-12-12T00:02:00Z"},{id:"b",source:"sessions",type:"session_break",start:"2026-12-12T00:05:00Z",end:"2026-12-12T00:10:00Z"},{id:"c",source:"vision",type:"gaze_away",start:report.started_at,end:report.as_of}]);assert.equal(rows.length,2);assert.equal(rows[0].width,20);assert.equal(rows[1].left,50);assert.equal(rows[1].width,50);assert.equal(csvFilename('attachment; filename="../../report.csv"','id'),"report.csv");assert.equal(csvFilename('attachment; filename="error.html"','id'),"focusstudy-id.csv");assert.equal(xlsxFilename('attachment; filename="../../report.xlsx"','id'),"report.xlsx");assert.equal(xlsxFilename('attachment; filename="error.html"','id'),"focusstudy-id.xlsx");
});
test("compactTimeline merges consecutive calibrations and folds short pauses without inflating active time",()=>{
 const report={started_at:"2026-12-12T00:00:00Z",as_of:"2026-12-12T00:20:00Z"};
 const segs=timelineSegments(report,[
  {id:"1",source:"sessions",type:"session_calibration",start:"2026-12-12T00:00:00Z",end:"2026-12-12T00:00:04Z"},
  {id:"2",source:"sessions",type:"session_calibration",start:"2026-12-12T00:00:04Z",end:"2026-12-12T00:00:10Z"},
  {id:"3",source:"sessions",type:"session_active",start:"2026-12-12T00:00:10Z",end:"2026-12-12T00:00:25Z"},
  {id:"4",source:"sessions",type:"session_paused",start:"2026-12-12T00:00:25Z",end:"2026-12-12T00:00:30Z"},
  {id:"5",source:"sessions",type:"session_active",start:"2026-12-12T00:00:30Z",end:"2026-12-12T00:10:30Z"},
  {id:"6",source:"sessions",type:"session_break",start:"2026-12-12T00:10:30Z",end:"2026-12-12T00:15:30Z"},
  {id:"7",source:"sessions",type:"session_active",start:"2026-12-12T00:15:30Z",end:"2026-12-12T00:20:00Z"},
 ]);
 const result=compactTimeline(segs);
 assert.equal(result.compacted,true);
 assert.equal(result.items.length,3);
 assert.equal(result.items[0].type,"session_active");
 assert.equal(result.items[0].duration,615000);
 assert.equal(result.items[0].shortPauses,1);
 assert.equal(result.summary.calibrationCount,2);
 assert.equal(result.summary.calibrationMs,10000);
 assert.equal(result.summary.pauseCount,1);
 assert.equal(result.summary.pauseMs,5000);
});
test("compactActivityItems excludes session timeline duplicates and merges prompt sent/shown/feedback into one entry",()=>{
 const report={support_history:{links:[{prompt_id:"p1",reason:"gaze_away",feedback:"taking_notes",helpful:true}]}};
 const events=[
  {id:"s1",source:"sessions",category:"system",type:"session_active",start:"2026-12-12T00:00:00Z",end:"2026-12-12T00:10:00Z"},
  {id:"o1",source:"gaze",category:"observation",type:"gaze_away",start:"2026-12-12T00:02:00Z",end:"2026-12-12T00:02:10Z"},
  {id:"p1-sent",source:"support",category:"system",type:"support_prompt_sent",start:"2026-12-12T00:02:10Z",end:"2026-12-12T00:02:10Z",quality:{reason:"gaze_away"}},
  {id:"p1",source:"support",category:"system",type:"support_prompt_shown",start:"2026-12-12T00:02:10Z",end:"2026-12-12T00:02:10Z",quality:{reason:"gaze_away"}},
  {id:"f1",source:"support",category:"system",type:"support_feedback_taking_notes",start:"2026-12-12T00:02:15Z",end:"2026-12-12T00:02:15Z"},
 ];
 const rows=compactActivityItems(report,events);
 assert.equal(rows.length,2);
 assert.equal(rows[0].kind,"observation");
 assert.equal(rows[1].kind,"prompt");
 assert.equal(rows[1].feedback,"taking_notes");
 assert.equal(rows[1].helpful,true);
 const filtered=compactActivityItems(report,events,"gaze_away");
 assert.equal(filtered.length,1);
 assert.equal(filtered[0].id,"o1");
});
