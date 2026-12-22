
document.addEventListener('DOMContentLoaded', () => {
  const $ = id => document.getElementById(id);

  const content = $('historyContent');

  const state = {
    bookings: [],
    tab: 'upcoming',
    page: 1,
    size: 5,
    ready: false,
    error: '',
    requests: new Map(),
    csrf: ''
  };

  const titles = {
    upcoming: 'Danh sách lịch hẹn sắp tới',
    completed: 'Danh sách lịch hẹn đã hoàn thành',
    cancelled: 'Danh sách lịch hẹn đã hủy'
  };

  const escapeHTML = value =>
    String(value ?? '').replace(/[&<>"']/g, c => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    }[c]));

  const first = (obj, keys, fallback = '') => {
    for (const k of keys) {
      if (
        obj[k] !== undefined &&
        obj[k] !== null &&
        String(obj[k]).trim() !== ''
      ) {
        return String(obj[k]).trim();
      }
    }
    return fallback;
  };

  const parseDate = value => {
    if (!value) return null;

    const s = String(value).trim();

    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);

    if (m) {
      const d = new Date(+m[1], +m[2] - 1, +m[3]);

      return (
        d.getFullYear() === +m[1] &&
        d.getMonth() === +m[2] - 1 &&
        d.getDate() === +m[3]
      ) ? d : null;
    }

    m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})/);

    if (m) {
      const d = new Date(+m[3], +m[2] - 1, +m[1]);

      return (
        d.getFullYear() === +m[3] &&
        d.getMonth() === +m[2] - 1 &&
        d.getDate() === +m[1]
      ) ? d : null;
    }

    const d = new Date(s);

    return Number.isNaN(d.getTime()) ? null : d;
  };

  const formatDate = d =>
    d ? d.toLocaleDateString('vi-VN') : 'Chưa cập nhật';

  const classify = (raw, date) => {
    const s = String(raw || '')
      .trim()
      .toLocaleLowerCase('vi');

    if (
      s.includes('hủy') ||
      s.includes('huỷ') ||
      s.includes('cancel')
    ) {
      return 'cancelled';
    }

    if (
      s.includes('hoàn tất') ||
      s.includes('hoàn thành') ||
      s.includes('đã khám') ||
      s.includes('completed') ||
      s.includes('done')
    ) {
      return 'completed';
    }

    // Không tự coi lịch quá ngày là đã hoàn thành.
    return 'upcoming';
  };

  const normalize = (b, i) => {
    const rawDate = first(b, [
      'date',
      'appointmentDate',
      'NgayKham',
      'ngay_kham'
    ]);

    const date = parseDate(rawDate);

    const status = first(
      b,
      ['status', 'TrangThai', 'trang_thai'],
      'Chờ xác nhận'
    );

    return {
      id: first(
        b,
        ['code', 'bookingCode', 'Id', 'id', 'MaLichHen'],
        `Lịch hẹn ${i + 1}`
      ),

      doctor: first(
        b,
        ['doctor', 'doctorName', 'BacSi', 'ten_bac_si'],
        'Chưa cập nhật bác sĩ'
      ),

      specialty: first(
        b,
        [
          'specialty',
          'specialtyName',
          'ChuyenKhoa',
          'ten_chuyen_khoa'
        ],
        'Chưa cập nhật chuyên khoa'
      ),

      date,
      rawDate,

      time: first(b, [
        'time',
        'appointmentTime',
        'GioKham',
        'gio_kham'
      ]),

      room: first(b, [
        'room',
        'Room',
        'PhongKham',
        'phong_kham'
      ]),

      status,
      group: classify(status, date),
      raw: b
    };
  };

  function updateIcons() {
    if (window.lucide) {
      window.lucide.createIcons();
    }
  }

  function showMessage(message, isError = false) {
    content.innerHTML = `
      <div class="empty-state ${isError ? 'error-state' : ''}">
        <i data-lucide="${isError ? 'alert-circle' : 'calendar-days'}"></i>

        <p>${escapeHTML(message)}</p>

        ${
          !isError
            ? '<a href="dat-lich.html">Đặt lịch khám ngay</a>'
            : ''
        }
      </div>
    `;

    updateIcons();
  }

  function filtered() {
    const specialty = $('specialtyFilter').value;
    const timeFilter = $('timeFilter').value;

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    return state.bookings
      .filter(b => {
        if (
          b.group !== state.tab ||
          (
            specialty !== 'all' &&
            b.specialty !== specialty
          )
        ) {
          return false;
        }

        if (timeFilter === 'all') return true;

        if (!b.date) return false;

        const d = b.date;

        if (timeFilter === 'month') {
          return (
            d.getMonth() === today.getMonth() &&
            d.getFullYear() === today.getFullYear()
          );
        }

        if (timeFilter === 'year') {
          return d.getFullYear() === today.getFullYear();
        }

        if (timeFilter === 'next30') {
          const end = new Date(today);
          end.setDate(end.getDate() + 30);

          return d >= today && d <= end;
        }

        return true;
      })
      .sort((a, b) => {
        const x = a.date?.getTime() ?? 0;
        const y = b.date?.getTime() ?? 0;

        return state.tab === 'upcoming'
          ? x - y
          : y - x;
      });
  }

  // ==========================================
  // HO SO BENH AN DIEN TU
  // ==========================================

  let medicalRequestId = 0;

  function medicalEscape(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function medicalDate(value) {
    if (!value) return '';

    return String(value)
      .slice(0, 10)
      .split('-')
      .reverse()
      .join('/');
  }

  async function renderMedicalRecords() {
    const requestId = ++medicalRequestId;

    const content = $('historyContent');
    const filters = document.querySelector('.list-filters');

    $('listTitle').textContent = 'Hồ sơ bệnh án của tôi';

    document.querySelectorAll('.appointment-tab')
      .forEach(btn => {
        const active = btn.dataset.tab === 'records';

        btn.classList.toggle('active', active);
        btn.setAttribute('aria-selected', String(active));
      });

    if (filters) filters.style.display = 'none';
    const pageButtons = document.querySelector('.page-buttons');

if (pageButtons) {
    pageButtons.style.display = 'none';
}

    $('pageInfo').textContent = '';

    content.innerHTML = `
      <div class="empty-state">
        Đang tải hồ sơ bệnh án...
      </div>
    `;

    try {
      const response = await fetch(
        '/api/my-medical-records',
        {
          credentials: 'include',
          cache: 'no-store'
        }
      );

      const data = await response.json();

      if (
        requestId !== medicalRequestId ||
        state.tab !== 'records'
      ) return;

      if (response.status === 401) {
    PatientAuth.requireLogin();
    return;
}

      if (!response.ok || !data.success) {
        throw new Error('Không thể tải hồ sơ bệnh án.');
      }

      const records = Array.isArray(data.records)
        ? data.records
        : [];

      $('tabRecords').textContent =
        `(${records.length})`;

      $('pageInfo').textContent =
        `${records.length} hồ sơ bệnh án`;

      if (!records.length) {
        content.innerHTML = `
          <div class="empty-state medical-empty">
            <i data-lucide="file-text"></i>
            <h3>Chưa có hồ sơ bệnh án</h3>
            <p>Kết quả khám sẽ xuất hiện tại đây
            sau khi bác sĩ hoàn thành lượt khám.</p>
          </div>
        `;

        window.lucide?.createIcons();
        return;
      }

      content.innerHTML = records.map(r => `
        <article class="medical-record-card">

          <div class="medical-record-header">
            <div class="medical-record-icon">
              <i data-lucide="file-text"></i>
            </div>

            <div class="medical-record-title">
              <h3>
                ${medicalEscape(r.specialty || 'Khám bệnh')}
              </h3>

              <p>
                ${medicalEscape(medicalDate(r.date))}
                · ${medicalEscape(r.time)}
              </p>

              <p>
                ${medicalEscape(r.appointment_code)}
                · ${medicalEscape(r.patient_code)}
              </p>
            </div>

            <span class="medical-record-status">
              Đã khám
            </span>
          </div>

          <div class="medical-record-info">
            <p>
              <strong>Bệnh nhân:</strong>
              ${medicalEscape(r.patient)}
            </p>

            <p>
              <strong>Bác sĩ:</strong>
              ${medicalEscape(r.doctor)}
            </p>
          </div>

          <details class="medical-record-details">
            <summary>Xem kết quả khám</summary>

            <div class="medical-record-section">
              <h4>
                <i data-lucide="stethoscope"></i>
                Chẩn đoán
              </h4>
              <p>${medicalEscape(
                r.diagnosis || 'Chưa ghi nhận.'
              )}</p>
            </div>

            <div class="medical-record-section">
              <h4>
                <i data-lucide="pill"></i>
                Đơn thuốc
              </h4>
              <p>${medicalEscape(
                r.prescription || 'Chưa có đơn thuốc.'
              )}</p>
            </div>

            <div class="medical-record-section">
              <h4>
                <i data-lucide="clipboard-list"></i>
                Ghi chú của bác sĩ
              </h4>
              <p>${medicalEscape(
                r.note || 'Không có ghi chú.'
              )}</p>
            </div>
          </details>

        </article>
      `).join('');

      window.lucide?.createIcons();

    } catch (error) {
      if (
        requestId !== medicalRequestId ||
        state.tab !== 'records'
      ) return;

      $('tabRecords').textContent = '';

      content.innerHTML = `
        <div class="empty-state">
          Không thể tải hồ sơ bệnh án.
          Vui lòng thử lại.
        </div>
      `;
    }
  }

  function render() {
    if (state.tab === 'records') {
    renderMedicalRecords();
    return;
}

medicalRequestId++;
const medicalFilters =
    document.querySelector('.list-filters');

if (medicalFilters) {
    medicalFilters.style.display = '';
}
const pageButtons = document.querySelector('.page-buttons');

if (pageButtons) {
    pageButtons.style.display = '';
}
    $('listTitle').textContent = titles[state.tab];

    for (const tab of [
      'upcoming',
      'completed',
      'cancelled'
    ]) {
      const n = state.bookings.filter(
        b => b.group === tab
      ).length;

      const suffix =
        tab[0].toUpperCase() + tab.slice(1);

      $('tab' + suffix).textContent = `(${n})`;
      $('stat' + suffix).textContent = n;
    }

    document
      .querySelectorAll('.appointment-tab')
      .forEach(btn => {
        const active =
          btn.dataset.tab === state.tab;

        btn.classList.toggle('active', active);

        btn.setAttribute(
          'aria-selected',
          String(active)
        );
      });

    if (!state.ready) {
      $('pageInfo').textContent = state.error
        ? 'Không tải được dữ liệu'
        : 'Đang tải...';

      $('prevPage').disabled = true;
      $('nextPage').disabled = true;

      return;
    }

    const list = filtered();

    const pages = Math.max(
      1,
      Math.ceil(list.length / state.size)
    );

    state.page = Math.min(state.page, pages);

    const start =
      (state.page - 1) * state.size;

    if (!list.length) {
      showMessage(
        'Không có lịch hẹn phù hợp với bộ lọc hiện tại.'
      );
    } else {
      content.innerHTML = list
        .slice(start, start + state.size)
        .map(b => {
          const day = b.date
            ? String(b.date.getDate()).padStart(2, '0')
            : '--';

          const month = b.date
            ? 'THÁNG ' +
              String(b.date.getMonth() + 1).padStart(2, '0')
            : 'CHƯA RÕ';

          const weekday = b.date
            ? b.date.toLocaleDateString(
                'vi-VN',
                { weekday: 'long' }
              )
            : 'Ngày khám';

          const cls =
            b.group === 'cancelled'
              ? 'cancelled'
              : b.group === 'completed'
                ? 'completed'
                : /xác nhận/i.test(b.status) &&
                  !/chờ/i.test(b.status)
                  ? 'confirmed'
                  : '';

          return `
            <article class="appointment-card">

              <div class="date-tile">
                <small>${escapeHTML(month)}</small>
                <strong>${day}</strong>
                <span>${escapeHTML(weekday)}</span>
              </div>

              <div class="appointment-body">

                <div class="appointment-top">
                  <div>
                    <h3>${escapeHTML(b.doctor)}</h3>

                    <p class="appointment-specialty">
                      ${escapeHTML(b.specialty)}
                    </p>
                  </div>

                  <span class="status-pill ${cls}">
                    ${escapeHTML(b.status)}
                  </span>
                </div>

                <div class="appointment-meta">

                  <span>
                    <i data-lucide="clock-3"></i>
                    ${escapeHTML(
                      b.time || 'Chưa cập nhật giờ'
                    )}
                  </span>

                  ${
                    b.room
                      ? `
                        <span>
                          <i data-lucide="map-pin"></i>
                          ${escapeHTML(b.room)}
                        </span>
                      `
                      : ''
                  }
                </div>

                ${requestSummary(b)}
                <div class="appointment-actions">
                  ${rescheduleButton(b)}
                  ${cancelButton(b)}
                  <button
                    type="button"
                    class="outline-action"
                    data-detail="${state.bookings.indexOf(b)}"
                  >
                    Xem chi tiết
                  </button>
                </div>

              </div>
            </article>
          `;
        })
        .join('');
    }

    $('pageInfo').textContent = list.length
      ? `Hiển thị ${start + 1} – ${Math.min(
          start + state.size,
          list.length
        )} của ${list.length} lịch hẹn`
      : '0 lịch hẹn';

    $('pageNumber').textContent = state.page;

    $('prevPage').disabled =
      state.page <= 1;

    $('nextPage').disabled =
      state.page >= pages;

    updateIcons();
  }

  function populateSpecialties() {
    const specialties = [
      ...new Set(
        state.bookings.map(b => b.specialty)
      )
    ].sort((a, b) => a.localeCompare(b, 'vi'));

    $('specialtyFilter').innerHTML =
      '<option value="all">Tất cả chuyên khoa</option>';

    for (const name of specialties) {
      const option = document.createElement('option');

      option.value = name;
      option.textContent = name;

      $('specialtyFilter').appendChild(option);
    }
  }

  function openDetail(index) {
    const b = state.bookings[index];

    if (!b) return;

    const rows = [
      ['Mã lịch hẹn', b.id],
      ['Bác sĩ', b.doctor],
      ['Chuyên khoa', b.specialty],
      ['Ngày khám', formatDate(b.date)],
      ['Giờ khám', b.time || 'Chưa cập nhật'],
      ['Cơ sở khám', 'Phòng khám MediCare'],
      ['Phòng bác sĩ', b.room || 'Chưa cập nhật'],
      ['Trạng thái', b.status]
    ];

    $('detailContent').innerHTML = rows
      .map(([key, value]) => `
        <div class="detail-row">
          <span>${escapeHTML(key)}</span>
          <strong>${escapeHTML(value)}</strong>
        </div>
      `)
      .join('');

    $('appointmentModal').hidden = false;

    updateIcons();
  }

  function closeDetail() {
    $('appointmentModal').hidden = true;
  }

  // Chuyển tab
  document
    .querySelectorAll('.appointment-tab')
    .forEach(btn => {
      btn.addEventListener('click', () => {
        state.tab = btn.dataset.tab;
        state.page = 1;
        render();
      });
    });

  // Bộ lọc
  $('timeFilter').addEventListener('change', () => {
    state.page = 1;
    render();
  });

  $('specialtyFilter').addEventListener('change', () => {
    state.page = 1;
    render();
  });

  // Phân trang
  $('prevPage').addEventListener('click', () => {
    if (state.page > 1) {
      state.page--;
      render();
    }
  });

  $('nextPage').addEventListener('click', () => {
    state.page++;
    render();
  });

  // Xem chi tiết lịch hẹn
  content.addEventListener('click', e => {
      const change = e.target.closest('[data-reschedule]');

    if (change) {
      openReschedule(Number(change.dataset.reschedule));
      return;
    }
    const cancel = e.target.closest('[data-request-cancel]');
    if (cancel) { openCancel(Number(cancel.dataset.requestCancel)); return; }
    const btn = e.target.closest('[data-detail]');

    if (btn) {
      openDetail(Number(btn.dataset.detail));
    }
  });

  $('closeDetail').addEventListener(
    'click',
    closeDetail
  );

  $('appointmentModal').addEventListener(
    'click',
    e => {
      if (e.target === $('appointmentModal')) {
        closeDetail();
      }
    }
  );

  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      closeDetail();
    }
  });

  // LẤY LỊCH HẸN THẬT TỪ BACKEND
async function loadHistory() {
    try {
        const user = await PatientAuth.requireUser();

        if (!user) return;

      const response = await fetch(
        '/api/my-appointments',
        {
          method: 'GET',
          headers: {
            Accept: 'application/json'
          },
          credentials: 'include',
          cache: 'no-store'
        }
      );

      const data = await response.json();

      if (
        !response.ok ||
        data.success !== true
      ) {
        throw new Error(
          data.message ||
          'Không tải được lịch hẹn.'
        );
      }

      state.bookings = (
        Array.isArray(data.appointments)
          ? data.appointments
          : []
      ).map(normalize);

      state.ready = true;
      try { await loadRequests(); } catch (e) { state.csrf=''; console.error(e); }
      loadMail(false).catch(console.error);

      populateSpecialties();
      render();

    } catch (error) {
      console.error(
        'Lỗi tải lịch hẹn:',
        error
      );

      state.error =
        error.message || 'Lỗi kết nối';

      showMessage(
        'Chưa thể tải lịch hẹn: ' + state.error,
        true
      );

      $('pageInfo').textContent =
        'Chưa tải được';
    }
  }

  async function callApi(path, options={}) {
    const response=await fetch(path,{credentials:'include',cache:'no-store',...options});
    if (response.status === 401) {
    PatientAuth.requireLogin();
    throw new Error('Phiên đăng nhập đã hết hạn.');
  }
    const data=await response.json();
    if(!response.ok || !data.success) throw new Error(data.message || 'Không thể kết nối hệ thống.');
    return data;
  }
  async function loadRequests(){
    const data=await callApi('/api/cancel-requests');
    state.csrf=data.csrf; state.requests=new Map();
    for(const item of data.requests){if(!state.requests.has(item.appointment_id)) state.requests.set(item.appointment_id,item);}
  }
  function requestSummary(b){
    const r=state.requests.get(Number(b.raw.id));
    if(r?.status==='PENDING') return '<p class="cancel-pending">Chờ Admin duyệt hủy — lịch vẫn có hiệu lực.</p>';
    if(r?.status==='REJECTED') return `<p class="cancel-result">Yêu cầu hủy bị từ chối: ${escapeHTML(r.resolution || '—')}</p>`;
    if(r?.status==='APPROVED') return `<p class="cancel-result">Đã duyệt hủy: ${escapeHTML(r.resolution || '—')}</p>`;
    if(b.group==='upcoming' && !b.raw.verified_owner) return '<p class="cancel-hint">Lịch cũ chưa liên kết tài khoản. Liên hệ Admin nếu cần hủy.</p>';
    return '';
  }
  function cancelButton(b){
    const r=state.requests.get(Number(b.raw.id));
    if(!state.csrf || !b.raw.can_cancel || r?.status==='PENDING') return '';
    return `<button type="button" class="outline-action cancel-action" data-request-cancel="${state.bookings.indexOf(b)}">Yêu cầu hủy lịch</button>`;
  }

  // ==========================================
  // CHUC NANG DOI LICH HEN
  // ==========================================

  let selectedReschedule = null;
  let slotRequestId = 0;

  function rescheduleButton(b) {
    const r = state.requests.get(Number(b.raw.id));

    if (Number(b.raw.reschedule_count) >= 1
        && b.group === 'upcoming') {
      return `
        <button type="button"
                class="outline-action"
                disabled>
          Đã đổi lịch (1/1)
        </button>`;
    }

    if (!state.csrf
        || !b.raw.can_reschedule
        || r?.status === 'PENDING') {
      return '';
    }

    return `
      <button type="button"
              class="outline-action reschedule-action"
              data-reschedule="${state.bookings.indexOf(b)}">
        Đổi lịch hẹn
      </button>`;
  }

  function localDateString(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');

    return `${y}-${m}-${d}`;
  }

  function openReschedule(index) {
    const b = state.bookings[index];

    if (!b?.raw.can_reschedule) return;

    const r = state.requests.get(Number(b.raw.id));

    if (r?.status === 'PENDING') return;

    selectedReschedule = b;
    slotRequestId++;

    $('rescheduleBooking').textContent =
      b.id + ' · ' + b.doctor + ' · ' +
      formatDate(b.date) + ' ' + b.time;

    $('rescheduleDate').min = localDateString(new Date());
    $('rescheduleDate').value = '';

    $('rescheduleTime').innerHTML =
      '<option value="">Chọn ngày khám trước</option>';

    $('rescheduleTime').disabled = true;
    $('rescheduleError').textContent = '';
    $('rescheduleModal').hidden = false;
  }

  function closeReschedule() {
    slotRequestId++;
    $('rescheduleModal').hidden = true;
    selectedReschedule = null;
  }

  $('rescheduleClose').addEventListener(
    'click',
    closeReschedule
  );

  $('rescheduleDate').addEventListener(
    'change',
    async () => {

      const booking = selectedReschedule;
      const requestId = ++slotRequestId;

      if (!booking) return;

      const date = $('rescheduleDate').value;
      const select = $('rescheduleTime');

      $('rescheduleError').textContent = '';
      select.disabled = true;

      select.innerHTML =
        '<option value="">Đang tải khung giờ...</option>';

      if (!date) {
        select.innerHTML =
          '<option value="">Chọn ngày khám trước</option>';
        return;
      }

      try {
        const params = new URLSearchParams({
          bac_si_id: booking.raw.doctor_id,
          ngay_kham: date
        });

        const response = await fetch(
          '/api/lich-lam-viec?' + params.toString(),
          {
            credentials: 'include',
            cache: 'no-store'
          }
        );

        const data = await response.json();

        if (requestId !== slotRequestId) return;

        if (!response.ok || data.status !== 'success') {
          throw new Error(
            data.message || 'Không tải được khung giờ.'
          );
        }

        
        const slots = data.data || [];
        let availableCount = 0;

        select.innerHTML =
          '<option value="">Chọn khung giờ mới</option>';

        for (const slot of slots) {

          const option = document.createElement('option');

          const isPast =
            new Date(date + 'T' + slot.start + ':00') <= new Date();

          const isCurrent =
            booking.date &&
            date === localDateString(booking.date) &&
            slot.start === String(booking.time).slice(0, 5);

          option.value = slot.start;

          let label;

          if (isPast) {
            label = 'Đã qua giờ';

          } else if (isCurrent) {
            label = 'Lịch hiện tại';

          } else if (Number(slot.booked) > 0) {
            label = 'Đã có lịch';

          } else if (slot.available !== true) {
            label = 'Ca đã đầy';

          } else {
            label = 'Còn trống';
            availableCount++;
          }

          option.disabled = label !== 'Còn trống';

          option.textContent = slot.time + ' - ' + label;

          select.appendChild(option);
        }

        if (!availableCount) {
          $('rescheduleError').textContent =
            'Bác sĩ không còn khung giờ trống trong ngày này.';
        }

        select.disabled = slots.length === 0;


      } catch (err) {
        if (requestId !== slotRequestId) return;

        select.innerHTML =
          '<option value="">Không tải được khung giờ</option>';

        $('rescheduleError').textContent = err.message;
      }
    }
  );

  $('rescheduleForm').addEventListener(
    'submit',
    async e => {

      e.preventDefault();

      const booking = selectedReschedule;

      if (!booking) return;

      const ngay_kham = $('rescheduleDate').value;
      const gio_kham = $('rescheduleTime').value;

      if (!ngay_kham || !gio_kham
    || $('rescheduleTime').disabled
    || $('rescheduleTime').selectedOptions[0]?.disabled) {
          $('rescheduleError').textContent =
          'Vui lòng chọn đầy đủ ngày và giờ khám mới.';
        return;
      }

      if (!confirm(
        'Bạn chỉ được đổi lịch một lần. ' +
        'Bạn có chắc chắn muốn đổi lịch không?'
      )) {
        return;
      }

      const btn = e.currentTarget.querySelector(
        'button[type="submit"]'
      );

      btn.disabled = true;
      btn.textContent = 'Đang xử lý...';

      $('rescheduleClose').disabled = true;
      $('rescheduleDate').disabled = true;
      $('rescheduleTime').disabled = true;

      $('rescheduleError').textContent = '';

      try {
        const data = await callApi(
          '/api/my-appointments/' +
          Number(booking.raw.id) +
          '/reschedule',
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-Cancel-CSRF': state.csrf
            },
            body: JSON.stringify({
              ngay_kham,
              gio_kham
            })
          }
        );

        closeReschedule();

        alert(data.message || 'Đổi lịch thành công!');

        await loadHistory();

      } catch (err) {
        $('rescheduleError').textContent = err.message;

      } finally {
        btn.disabled = false;
        btn.textContent = 'Xác nhận đổi lịch';

        $('rescheduleClose').disabled = false;
        $('rescheduleDate').disabled = false;
        $('rescheduleTime').disabled = false;
      }
    }
  );

  // ==========================================
  // KET THUC CHUC NANG DOI LICH
  // ==========================================


  let selectedCancel=null;
  function openCancel(i){
    const b=state.bookings[i]; if(!b?.raw.can_cancel) return;
    selectedCancel=b; $('cancelBooking').textContent=b.id+' · '+b.doctor+' · '+formatDate(b.date)+' '+b.time;
    $('cancelReason').value=''; $('cancelError').textContent=''; $('cancelModal').hidden=false; $('cancelReason').focus();
  }
  $('cancelClose').addEventListener('click',()=>{$('cancelModal').hidden=true;});
  $('cancelForm').addEventListener('submit',async e=>{
    e.preventDefault(); if(!selectedCancel) return;
    const reason=$('cancelReason').value.trim(); if(!reason){$('cancelError').textContent='Vui lòng nhập lý do.';return;}
    const btn=e.currentTarget.querySelector('button[type="submit"]');btn.disabled=true;
    try{
      await callApi('/api/cancel-requests/'+Number(selectedCancel.raw.id),{method:'POST',headers:{'Content-Type':'application/json','X-Cancel-CSRF':state.csrf},body:JSON.stringify({reason})});
      $('cancelModal').hidden=true; await loadHistory();
    }catch(err){$('cancelError').textContent=err.message;}finally{btn.disabled=false;}
  });
  async function loadMail(show){
    const data=await callApi('/api/my-notifications');
    const count=$('mailCount'); count.textContent=data.unread>99?'99+':data.unread;count.hidden=!data.unread;
    if(!show)return;
    $('mailList').innerHTML=data.messages.length?data.messages.map(m=>`<details class="mc-mail-item ${m.read?'':'mc-mail-unread'}" data-mail-id="${Number(m.id)}"><summary>${escapeHTML(m.subject)}</summary><small>Đến: ${escapeHTML(m.email)} · ${escapeHTML(new Date(m.date).toLocaleString('vi-VN'))}</small><p>${escapeHTML(m.body)}</p></details>`).join(''):'<p>Chưa có thông báo.</p>';
    for(const el of $('mailList').querySelectorAll('details.mc-mail-unread')) el.addEventListener('toggle',async()=>{
      if(!el.open||!el.classList.contains('mc-mail-unread'))return;
      try{await callApi('/api/my-notifications/'+el.dataset.mailId+'/read',{method:'POST',headers:{'X-Cancel-CSRF':data.csrf}});el.classList.remove('mc-mail-unread');await loadMail(false);}catch(e){console.error(e);}
    });
  }
  $('patientBell').addEventListener('click',()=>{$('mailModal').hidden=false;$('mailList').textContent='Đang tải...';loadMail(true).catch(e=>{$('mailList').textContent=e.message;});});
  $('mailClose').addEventListener('click',()=>{$('mailModal').hidden=true;});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('cancelModal').hidden=true;$('mailModal').hidden=true;}});
  // Refresh after returning from Admin tab; no artificial success or fake data.
  document.addEventListener('visibilitychange',()=>{if(!document.hidden && $('cancelModal').hidden)loadHistory();});
  updateIcons();
  render();
  loadHistory();
});
