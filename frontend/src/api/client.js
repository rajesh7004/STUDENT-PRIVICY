import axios from 'axios';

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || '/api' });
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use((response) => response, (failure) => {
  const requestUrl = failure.config?.url || '';
  if (failure.response?.status === 401 && !requestUrl.endsWith('/auth/login')) {
    localStorage.removeItem('token');
    localStorage.removeItem('role');
    localStorage.removeItem('username');
    window.dispatchEvent(new Event('auth:expired'));
  }
  return Promise.reject(failure);
});

export default api;
