// Auto-hide flash messages after 4 seconds
document.querySelectorAll('.flash').forEach(el => {
    setTimeout(() => {
        el.style.transition = 'opacity 0.5s';
        el.style.opacity = '0';
        setTimeout(() => el.remove(), 500);
    }, 4000);
});

// Show selected filename under the drop zone
function showFileName(input, labelId) {
    const label = document.getElementById(labelId);
    if (!label) return;
    if (input.files && input.files.length > 0) {
        label.textContent = '✅ Selected: ' + input.files[0].name;
        label.style.color = '#2e7d4f';
    } else {
        label.textContent = '';
    }
}

// Student search filter
function filterTable() {
    const input = document.getElementById('studentSearch');
    if (!input) return;
    const filter = input.value.toUpperCase();
    const table = document.getElementById('studentTable');
    const rows = table.getElementsByTagName('tr');
    for (let i = 1; i < rows.length; i++) {
        const tds = rows[i].getElementsByTagName('td');
        let visible = false;
        for (let j = 0; j < tds.length; j++) {
            if (tds[j].textContent.toUpperCase().includes(filter)) {
                visible = true; break;
            }
        }
        rows[i].style.display = visible ? '' : 'none';
    }
}

function toggleFollowup(id) {
    var el = document.getElementById(id);
    el.style.display = el.style.display === 'none' ? 'block' : 'none';
}

function toggleResubmit(id) {
    var el = document.getElementById(id);
    el.style.display = el.style.display === 'none' ? 'block' : 'none';
}
