document.addEventListener('DOMContentLoaded', function () {
  const profileStatus = document.getElementById('profile-status');
  const trackerStatus = document.getElementById('tracker-status');

  // Profile elements
  const elAge = document.getElementById('profile-age');
  const elWeight = document.getElementById('profile-weight');
  const elHeight = document.getElementById('profile-height');
  const elGender = document.getElementById('profile-gender');
  const elGoals = document.getElementById('profile-goals');
  const elConditions = document.getElementById('profile-conditions');
  const elHabits = document.getElementById('profile-habits');
  const btnProfileSave = document.getElementById('profile-save');

  // Trackers
  const elWater = document.getElementById('tracker-water');
  const elSleep = document.getElementById('tracker-sleep');
  const elCalories = document.getElementById('tracker-calories');
  const btnTrackerSave = document.getElementById('tracker-save');

  // Charts
  const ctxWeight = document.getElementById('chart-weight') && document.getElementById('chart-weight').getContext('2d');
  const ctxSleep = document.getElementById('chart-sleep') && document.getElementById('chart-sleep').getContext('2d');
  const ctxHydration = document.getElementById('chart-hydration') && document.getElementById('chart-hydration').getContext('2d');
  let chartWeight, chartSleep, chartHydration;

  // helpers for smoothing and formatting
  function movingAverage(arr, windowSize = 3) {
    if (!Array.isArray(arr)) return [];
    const out = new Array(arr.length).fill(null);
    for (let i = 0; i < arr.length; i++) {
      const slice = arr.slice(Math.max(0, i - windowSize + 1), i + 1).filter(v => v !== null && v !== undefined && !isNaN(v));
      if (slice.length === 0) { out[i] = null; continue; }
      const sum = slice.reduce((s, v) => s + Number(v), 0);
      out[i] = sum / slice.length;
    }
    return out;
  }

  function formatNumberLabel(value, unit) {
    if (value === null || value === undefined || isNaN(value)) return '—';
    return `${Number(value).toFixed(unit === 'L' ? 1 : (unit === 'kg' ? 1 : 0))}${unit ? ' ' + unit : ''}`;
  }

  function initCharts() {
    if (ctxWeight) {
      chartWeight = new Chart(ctxWeight, {
        type: 'line',
        data: { labels: [], datasets: [
          { label: 'Weight (kg)', data: [], borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.05)', tension: 0.2 },
          { label: 'Smoothed', data: [], borderColor: '#60a5fa', borderDash: [6,4], backgroundColor: 'rgba(96,165,250,0.02)', tension: 0.3, pointRadius: 0 }
        ] },
        options: {
          responsive: true,
          scales: { y: { beginAtZero: false } },
          plugins: {
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const val = ctx.parsed.y;
                  return ctx.dataset.label + ': ' + formatNumberLabel(val, 'kg');
                }
              }
            }
          }
        }
      });
    }
    if (ctxSleep) {
      chartSleep = new Chart(ctxSleep, {
        type: 'bar',
        data: { labels: [], datasets: [{ label: 'Sleep (hrs)', data: [], backgroundColor: '#10b981' }] },
        options: { responsive: true, scales: { y: { beginAtZero: true, suggestedMax: 10 } }, plugins: { tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${formatNumberLabel(ctx.parsed.y,'')}` } } } }
      });
    }
    if (ctxHydration) {
      chartHydration = new Chart(ctxHydration, {
        type: 'line',
        data: { labels: [], datasets: [
          { label: 'Water (L)', data: [], borderColor: '#06b6d4', backgroundColor: 'rgba(6,182,212,0.06)', tension: 0.2 },
          { label: 'Smoothed water', data: [], borderColor: '#7dd3fc', borderDash: [6,4], backgroundColor: 'rgba(125,211,252,0.03)', tension: 0.3, pointRadius: 0 },
          { label: 'Calories', data: [], borderColor: '#f59e0b', backgroundColor: 'rgba(245,158,11,0.06)', tension: 0.2, yAxisID: 'cal' }
        ] },
        options: {
          responsive: true,
          scales: { y: { beginAtZero: true }, cal: { position: 'right', beginAtZero: true } },
          plugins: {
            tooltip: {
              mode: 'index',
              intersect: false,
              callbacks: {
                label: (ctx) => {
                  const unit = ctx.dataset.label.toLowerCase().includes('water') ? 'L' : (ctx.dataset.label.toLowerCase().includes('cal') ? ' kcal' : '');
                  return ctx.dataset.label + ': ' + formatNumberLabel(ctx.parsed.y, unit);
                }
              }
            }
          }
        }
      });
    }
  }

  function updateCharts(dashboard) {
    // weight history
    const weightHist = (dashboard && dashboard.weight_history) || null;
    if (chartWeight) {
      let labels = [];
      let data = [];
      if (Array.isArray(weightHist) && weightHist.length) {
        labels = weightHist.map(i => i.date || i.day || '');
        data = weightHist.map(i => Number(i.weight || i.value || 0));
      } else {
        // fallback: last 7 days using profile weight as last value
        const now = new Date();
        for (let i = 6; i >= 0; i--) {
          const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
          labels.push(d.toLocaleDateString());
          data.push(i === 6 && elWeight.value ? Number(elWeight.value) : null);
        }
      }
      chartWeight.data.labels = labels;
      chartWeight.data.datasets[0].data = data;
      chartWeight.update();
    }

    // sleep
    const sleepHist = (dashboard && dashboard.sleep_history) || null;
    if (chartSleep) {
      let labels = [];
      let data = [];
      if (Array.isArray(sleepHist) && sleepHist.length) {
        labels = sleepHist.map(i => i.date || '');
        data = sleepHist.map(i => Number(i.hours || i.value || 0));
      } else {
        labels = ['Today'];
        data = [elSleep.value ? Number(elSleep.value) : null];
      }
      chartSleep.data.labels = labels;
      chartSleep.data.datasets[0].data = data;
      chartSleep.update();
    }

    // hydration & calories
    const waterHist = (dashboard && dashboard.water_history) || null;
    const calHist = (dashboard && dashboard.calories_history) || null;
    if (chartHydration) {
      let labels = [];
      let waterData = [];
      let calData = [];
      if (Array.isArray(waterHist) && waterHist.length) {
        labels = waterHist.map(i => i.date || '');
        waterData = waterHist.map(i => Number(i.liters || i.value || 0));
      }
      if (Array.isArray(calHist) && calHist.length) {
        labels = labels.length ? labels : calHist.map(i => i.date || '');
        calData = calHist.map(i => Number(i.kcal || i.value || 0));
      }
      // fallback to today's trackers
      if (!labels.length) {
        labels = ['Today'];
        waterData = [elWater.value ? Number(elWater.value) : null];
        calData = [elCalories.value ? Number(elCalories.value) : null];
      }
      chartHydration.data.labels = labels;
      chartHydration.data.datasets[0].data = waterData;
      chartHydration.data.datasets[1].data = calData;
      chartHydration.update();
    }
  }


  async function fetchProfile() {
    try {
      const res = await fetch('/api/profile');
      if (res.status === 401) {
        profileStatus.textContent = 'Please log in to edit profile.';
        return;
      }
      const data = await res.json();
      if (data && data.profile) {
        const p = data.profile;
        elAge.value = p.age || '';
        elWeight.value = p.weight || '';
        elHeight.value = p.height || '';
        elGender.value = p.gender || '';
        elGoals.value = Array.isArray(p.goals) ? p.goals.join(', ') : (p.goals || '');
        elConditions.value = Array.isArray(p.medical_conditions) ? p.medical_conditions.join(', ') : (p.medical_conditions || '');
        elHabits.value = Array.isArray(p.daily_habits) ? p.daily_habits.join(', ') : (p.daily_habits || '');
      }
    } catch (err) {
      profileStatus.textContent = 'Unable to load profile.';
    }
  }

  async function saveProfile() {
    // validate before sending
    const validation = validateProfile();
    if (!validation.ok) {
      profileStatus.textContent = validation.message;
      return;
    }

    profileStatus.textContent = 'Saving...';
    btnProfileSave.disabled = true;
    const payload = {
      age: elAge.value ? Number(elAge.value) : null,
      weight: elWeight.value ? Number(elWeight.value) : null,
      height: elHeight.value ? Number(elHeight.value) : null,
      gender: elGender.value || '',
      goals: elGoals.value ? elGoals.value.split(',').map(s=>s.trim()).filter(Boolean) : [],
      medical_conditions: elConditions.value ? elConditions.value.split(',').map(s=>s.trim()).filter(Boolean) : [],
      daily_habits: elHabits.value ? elHabits.value.split(',').map(s=>s.trim()).filter(Boolean) : []
    };

    try {
      const res = await fetch('/api/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        profileStatus.textContent = 'Saved.';
        setTimeout(()=> profileStatus.textContent = '', 2000);
      } else if (res.status === 401) {
        profileStatus.textContent = 'Not authorized. Please log in.';
      } else {
        const txt = await res.text();
        profileStatus.textContent = 'Save failed: ' + txt;
      }
    } catch (err) {
      profileStatus.textContent = 'Save failed.';
    }
    btnProfileSave.disabled = false;
  }

  function validateProfile() {
    const age = elAge.value ? Number(elAge.value) : null;
    const weight = elWeight.value ? Number(elWeight.value) : null;
    const height = elHeight.value ? Number(elHeight.value) : null;
    const errors = [];
    if (age !== null) {
      if (!Number.isFinite(age) || age <= 0 || age > 120) errors.push('Age must be 1–120');
    }
    if (weight !== null) {
      if (!Number.isFinite(weight) || weight < 20 || weight > 500) errors.push('Weight must be between 20kg and 500kg');
    }
    if (height !== null) {
      if (!Number.isFinite(height) || height < 50 || height > 250) errors.push('Height must be between 50cm and 250cm');
    }
    if (errors.length) return { ok: false, message: errors.join('; ') };
    return { ok: true };
  }

  // clear status when user edits inputs
  [elAge, elWeight, elHeight, elGoals, elConditions, elHabits].forEach(el => {
    el && el.addEventListener('input', () => { profileStatus.textContent = ''; });
  });

  async function fetchDashboard() {
    try {
      const res = await fetch('/api/dashboard');
      if (res.status === 401) {
        trackerStatus.textContent = 'Please log in to save trackers.';
        return;
      }
      const data = await res.json();
      if (data && data.dashboard) {
        const d = data.dashboard;
        elWater.value = (d.water && d.water.today) || '';
        elSleep.value = (d.sleep && d.sleep.last_night) || '';
        elCalories.value = (d.calories && d.calories.today) || '';
        updateCharts(d);
      } else {
        // still update charts with any available tracker values
        updateCharts(null);
      }
      if (data && data.bmi) {
        // update BMI display if present on page
        const bmiEls = document.querySelectorAll('.stat-card h3');
        if (bmiEls && bmiEls.length) bmiEls[0].textContent = (data.bmi).toFixed(1);
      }
    } catch (err) {
      trackerStatus.textContent = 'Unable to load trackers.';
    }
  }

  async function saveDashboard() {
    trackerStatus.textContent = 'Saving...';
    const payload = {
      water: { today: elWater.value ? Number(elWater.value) : null },
      sleep: { last_night: elSleep.value ? Number(elSleep.value) : null },
      calories: { today: elCalories.value ? Number(elCalories.value) : null }
    };

    try {
      const res = await fetch('/api/dashboard', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        trackerStatus.textContent = 'Saved.';
        // refresh dashboard data and charts
        await fetchDashboard();
        setTimeout(()=> trackerStatus.textContent = '', 2000);
      } else if (res.status === 401) {
        trackerStatus.textContent = 'Not authorized. Please log in.';
      } else {
        const txt = await res.text();
        trackerStatus.textContent = 'Save failed: ' + txt;
      }
    } catch (err) {
      trackerStatus.textContent = 'Save failed.';
    }
  }

  // wire up
  btnProfileSave && btnProfileSave.addEventListener('click', saveProfile);
  btnTrackerSave && btnTrackerSave.addEventListener('click', saveDashboard);

  // initial load
  initCharts();
  fetchProfile();
  fetchDashboard();
});
