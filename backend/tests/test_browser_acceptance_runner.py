"""Browser-runner regression against a delayed roster DOM contract, without hosted mutations."""

import pytest
from scripts.browser_acceptance import select_roster, verify_roster_view


def test_browser_runner_selects_delayed_workspace_month_revision_and_data():
    playwright = pytest.importorskip("playwright.sync_api")
    # The controlled DOM starts on a wrong workspace/month with no roster. It only
    # renders a roster after the explicit intended revision is selected.
    with playwright.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            page = browser.new_page()
            page.set_content("""
            <label>Workspace<select id="workspace">
              <option value="wrong">Wrong</option><option value="qa">QA</option>
            </select></label>
            <label>Month<input id="month" type="month" value="2026-11"></label>
            <label>Roster version<select id="roster">
              <option value="">No roster</option>
            </select></label>
            <button id="nav">Roster Workspace</button><div id="content"></div>
            <script>
            const workspace=document.querySelector('#workspace');
            const month=document.querySelector('#month');
            const roster=document.querySelector('#roster');
            const content=document.querySelector('#content');
            const tabs=['Company','Pod','Brand','Process','Employee'];
            function update(){
              if(workspace.value==='qa'&&month.value==='2026-12'){
                requestAnimationFrame(()=>{
                  roster.innerHTML='<option value="old">Old</option>'+
                    '<option value="wanted">Wanted</option>';
                });
              }
            }
            workspace.onchange=update;month.oninput=update;month.onchange=update;
            function render(tab,filter=''){
              const grouped=['Brand','Process'].includes(tab);
              const n=grouped?(tab==='Brand'?25:5):filter?(tab==='Pod'?8:1):32;
              const buttons=tabs.map(x=>`<button data-tab="${x}">${x}</button>`).join('');
              const controls=['Pod','Employee'].includes(tab)?
                `<label>${tab} filter<select id="filter"><option value="">All</option>`+
                `<option value="${tab==='Pod'?'pod1':'emp1'}">First</option>`+
                '</select></label>':'';
              const rows=Array.from({length:n},(_,i)=>{
                const name=grouped?'Group'+i:'E'+String(i+1).padStart(2,'0');
                return `<tr><th>${name}</th><td>20</td></tr>`;
              }).join('');
              content.innerHTML=buttons+`<h2>${tab} roster</h2>`+controls+
                `<table class="roster-grid"><thead><tr>${'<th>Date</th>'.repeat(32)}`+
                `</tr></thead><tbody>${rows}</tbody></table>`;
              content.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>render(b.dataset.tab));
              const f=document.querySelector('#filter');
              if(f){f.value=filter;f.onchange=()=>render(tab,f.value);}
            }
            document.querySelector('#nav').onclick=()=>{
              if(roster.value==='wanted')requestAnimationFrame(()=>render('Company'));
            };
            </script>
            """)
            target = dict(
                workspace_id="qa",
                month="2026-12",
                roster_id="wanted",
                days=31,
                employees=32,
                brands=25,
                processes=5,
                pod_id="pod1",
                employee_id="emp1",
            )
            select_roster(page, target, timeout=5000)
            for tab in ("Company", "Pod", "Brand", "Process", "Employee"):
                verify_roster_view(page, tab, target, timeout=5000)
        finally:
            browser.close()
