export async function request(path, data) {
  const init = data === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  };
  const response = await fetch(path, init);
  const value = await response.json();
  if (!response.ok) throw new Error(value.error);
  return value;
}
