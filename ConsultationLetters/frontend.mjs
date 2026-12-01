// Legacy local bookmark; all four agents now share the authenticated workbench.
import http from 'node:http';
const port = Number(process.env.FRONTEND_PORT || 5174);
const workspace = 'http://127.0.0.1:'+Number(process.env.RRA_WORKBENCH_PORT || 11079)+'/workbench/#letters';
http.createServer((_req,res) => {
 res.writeHead(302,{Location:workspace,'Cache-Control':'no-store'});res.end();
}).listen(port,'127.0.0.1',()=>console.log(workspace));
