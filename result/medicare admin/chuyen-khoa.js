'use strict';

// Dữ liệu được tải từ SQL Server qua API Admin.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => Number(n || 0).toLocaleString('vi-VN') + ' ₫';
const norm = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
let data = [];
let selected = null;
let editing = null;
let busy = false;

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: 'same-origin',
    headers: {'Content-Type': 'application/json'},
    ...options
  });
  if (response.redirected && response.url.includes('/login')) {
    throw Error('Phiên đăng nhập hết hạn. Vui lòng đăng nhập lại.');
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.success) {
    throw Error(result.message || 'Không thể kết nối máy chủ.');
  }
  return result;
}

async function loadData() {
  try {
    const result = await api('/api/admin/specialties');
    data = result.data;
    if (!data.some(x => x.id === selected)) {
      selected = data.find(x => x.name === 'Tim mạch')?.id ?? data[0]?.id ?? null;
    }
    reset(); render(); updateDate();
  } catch (error) {
    toast(error.message);
    $('svcBody').innerHTML = '<tr><td colspan="5">Không thể tải dữ liệu SQL Server.</td></tr>';
  }
}

async function mutate(path, method, body) {
  if (busy) return false;
  busy = true;
  try {
    await api(path, {method, body: JSON.stringify(body)});
    await loadData();
    toast('Đã lưu thành công vào SQL Server');
    return true;
  } catch (error) {
    toast(error.message);
    return false;
  } finally { busy = false; }
}

function toast(t) {
  const el = $('toast');
  if (!el) return;

  el.textContent = t;
  el.classList.add('show');

  clearTimeout(window._ckToast);

  window._ckToast = setTimeout(
    () => el.classList.remove('show'),
    2600
  );
}

function current() {
  return data.find(s => s.id === selected);
}

function stats() {
  const services = data.flatMap(s => s.services);

  $('statSpec').textContent = data.length;
  $('statSvc').textContent = services.length;

  const fees = data.map(s => s.fee).filter(x => x > 0);

  $('statFee').textContent = money(
    fees.length ? Math.min(...fees) : 0
  );

  $('statSpecSub').textContent =
    data.reduce((n,s) => n + s.doctorCount, 0) +
    ' bác sĩ thuộc các chuyên khoa';

  $('statSvcSub').textContent =
    services.filter(s => s.status === 'active').length +
    ' đang hoạt động';
}

function renderSpecs() {
  const q = norm($('specSearch').value);
  const arr = data.filter(s => norm(s.name).includes(q));

  $('specList').innerHTML = arr.length
    ? arr.map(s => `
      <div class="ck-spec-item ${s.id === selected ? 'active' : ''}"
           data-id="${s.id}"
           role="button"
           tabindex="0">
        <div>
          <strong>${esc(s.name)}</strong>
          <small>${s.services.length} dịch vụ · ${s.doctorCount} bác sĩ</small>
          <small>Phí khám: ${money(s.fee)}</small>
        </div>
        <span class="ck-arrow">›</span>
      </div>
    `).join('')
    : '<p class="ck-hint">Không tìm thấy chuyên khoa.</p>';
}

function renderServices() {
  const s = current();
  if (!s) return;

  $('svcTitle').textContent = 'Dịch vụ ' + s.name;

  $('svcSub').textContent =
    s.services.length + ' dịch vụ · ' +
    s.services.filter(v => v.status === 'active').length +
    ' đang hoạt động · ' + s.doctorCount + ' bác sĩ';

  const q = norm($('svcSearch').value);
  const st = $('svcStatus').value;

  const arr = s.services.filter(v =>
    norm(v.name + ' ' + v.code).includes(q) &&
    (!st || st === v.status)
  );

  $('svcBody').innerHTML = arr.length
    ? arr.map(v => `
      <tr>
        <td>
          <strong>${esc(v.name)}</strong>
          <small>${esc(v.code)}</small>
        </td>
        <td>${v.duration} phút</td>
        <td>${money(v.fee)}</td>
        <td>
          <span class="status-pill ${v.status}">
            ${v.status === 'active'
              ? '● Hoạt động'
              : '● Tạm ngưng'}
          </span>
        </td>
        <td>
          <button class="btn-detail"
                  data-edit="${v.id}"
                  type="button">
            Chỉnh sửa
          </button>
        </td>
      </tr>
    `).join('')
    : `<tr>
        <td colspan="5"
            style="text-align:center;padding:28px;color:#87969b">
          Chưa có dịch vụ. Nhấn “Thêm dịch vụ” để tạo mới.
        </td>
      </tr>`;

  $('svcFoot').textContent =
    `Hiển thị ${arr.length} / ${s.services.length} dịch vụ thuộc chuyên khoa ${s.name}.`;
}

function render() {
  stats();
  renderSpecs();
  renderServices();
}

function reset() {
  editing = null;
  $('cfgForm').reset();
  $('cfgName').value = '';

  $('cfgFee').value = money(
    current()?.fee || 0
  ).replace(/[^\d]/g,'');

  $('cfgSub').textContent =
    'Thêm dịch vụ mới cho ' +
    (current()?.name || 'chuyên khoa');
}

// Chọn chuyên khoa
$('specList').addEventListener('click', e => {
  const node = e.target.closest('[data-id]');
  if (!node) return;

  selected = Number(node.dataset.id);
  reset();
  render();
});

$('specList').addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ' ') {
    const node = e.target.closest('[data-id]');

    if (node) {
      e.preventDefault();
      node.click();
    }
  }
});

// Tìm kiếm
$('specSearch').addEventListener('input', renderSpecs);
$('svcSearch').addEventListener('input', renderServices);
$('svcStatus').addEventListener('change', renderServices);

// Thêm dịch vụ
$('btnAddService').addEventListener('click', () => {
  reset();
  $('cfgName').focus();

  document.querySelector('.ck-config').scrollIntoView({
    behavior:'smooth',
    block:'nearest'
  });
});

// Hủy thay đổi
$('btnReset').addEventListener('click', reset);

// Chọn dịch vụ để chỉnh sửa
$('svcBody').addEventListener('click', e => {
  const b = e.target.closest('[data-edit]');
  if (!b) return;

  const v = current().services.find(
    x => x.id === Number(b.dataset.edit)
  );

  if (!v) return;

  editing = v.id;

  $('cfgName').value = v.name;
  $('cfgFee').value = String(v.fee);
  $('cfgDur').value = String(v.duration);
  $('cfgStatus').value = v.status;

  $('cfgSub').textContent = 'Đang chỉnh sửa ' + v.code;

  document.querySelector('.ck-config').scrollIntoView({
    behavior:'smooth',
    block:'nearest'
  });
});

// Lưu dịch vụ
$('cfgForm').addEventListener('submit', async e => {
  e.preventDefault();

  const s = current();
  const name = $('cfgName').value.trim();

  const fee = Number(
    $('cfgFee').value.replace(/[^\d]/g,'')
  );

  const duration = Number($('cfgDur').value);
  const status = $('cfgStatus').value;

  if (!name || fee <= 0 || duration <= 0) {
    toast('Vui lòng nhập tên, phí và thời lượng hợp lệ');
    return;
  }

  const path = editing !== null
    ? '/api/admin/services/' + editing
    : '/api/admin/specialties/' + s.id + '/services';
  await mutate(path, editing !== null ? 'PUT' : 'POST', {name, fee, duration, status});
});

// Thêm chuyên khoa
$('btnAddSpec').addEventListener('click', async () => {
  const name = prompt('Tên chuyên khoa mới:');
  if (name === null) return;

  const clean = name.trim();

  if (!clean || data.some(s => norm(s.name) === norm(clean))) {
    toast('Tên chuyên khoa trống hoặc đã tồn tại');
    return;
  }

  const fee = Number(
    prompt('Phí khám (VNĐ):','250000')
  );

  if (!Number.isFinite(fee) || fee <= 0) {
    toast('Phí khám không hợp lệ');
    return;
  }

  await mutate('/api/admin/specialties', 'POST', {name: clean, fee});
});

// Sửa chuyên khoa
$('editSpecLink').addEventListener('click', async e => {
  e.preventDefault();

  const s = current();
  if (!s) return;

  const name = prompt('Tên chuyên khoa:',s.name);
  if (name === null) return;

  const clean = name.trim();

  if (!clean || data.some(
    x => x.id !== s.id && norm(x.name) === norm(clean)
  )) {
    toast('Tên không hợp lệ hoặc bị trùng');
    return;
  }

  const fee = Number(
    prompt('Phí khám (VNĐ):',String(s.fee))
  );

  if (!Number.isFinite(fee) || fee <= 0) {
    toast('Phí khám không hợp lệ');
    return;
  }

  await mutate('/api/admin/specialties/' + s.id, 'PUT', {name: clean, fee});
});

// Ngày giờ
function updateDate() {
  const now = new Date();


  if ($('syncTime')) {
    $('syncTime').textContent =
      'Dữ liệu được đồng bộ lúc ' +
      now.toLocaleTimeString('vi-VN', {
        hour:'2-digit',
        minute:'2-digit'
      });
  }
}

// Menu điện thoại
$('menuBtn')?.addEventListener('click', () => {
  $('sidebar')?.classList.toggle('open');
});

// Khởi tạo dữ liệu từ SQL, không dùng localStorage.
loadData();
