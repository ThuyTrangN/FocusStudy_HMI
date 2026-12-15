import test from 'node:test';
import assert from 'node:assert/strict';
import {reportReason,reportSource} from './reportLabels.js';
test('report reasons use readable descriptions and do not expose unknown diagnostics',()=>{
 assert.equal(reportReason({reason:'gaze_away'}),'Ghi nhận hướng nhìn lệch khỏi vùng đã hiệu chỉnh.');
 assert.equal(reportReason({reason:'head_down',reasons:['head_down','gaze_away']}),'Ghi nhận đầu cúi xuống. Ghi nhận hướng nhìn lệch khỏi vùng đã hiệu chỉnh.');
 for(const reason of ['unmapped_code','C:\\private\\server.py: traceback','constructor','toString',null])assert.equal(reportReason({reason}),'');
 assert.equal(reportReason(null),'');assert.equal(reportSource('backend_path'),'Chưa có thông tin');
});
