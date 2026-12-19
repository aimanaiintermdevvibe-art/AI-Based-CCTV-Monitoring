import { useEffect, useState } from "react";
import { api } from "../api.js";
import { DEMO_EMPLOYEES } from "../demoData.js";
import { Empty, Modal } from "./ui.jsx";
import { Avatar } from "./people.jsx";
import { IconTrash } from "./Icons.jsx";

export default function EmployeesModal({ onClose, notify, onSaved }) {
  const [list, setList] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .employees()
      .then(setList)
      .catch(() => setList(DEMO_EMPLOYEES.map((e) => ({ ...e, code: `EMP-${e.id.slice(1)}`, department: "Operations" }))));
  }, [notify]);

  const set = (i, k, v) => setList((l) => l.map((e, j) => (j === i ? { ...e, [k]: v } : e)));
  const add = () =>
    setList((l) => {
      const n = l.length + 1;
      let id = `e${n}`;
      while (l.some((e) => e.id === id)) id = `e${Math.floor(Math.random() * 9000) + 100}`;
      return [...l, { id, code: `EMP-${1000 + n}`, name: "", role: "", department: "" }];
    });
  const save = async () => {
    setSaving(true);
    try {
      const saved = await api.saveEmployees(list.filter((e) => e.name.trim()));
      notify("Employees saved. Assign them to workstations in Zones.", "success");
      onSaved && onSaved(saved);
      onClose();
    } catch (e) {
      notify(e.message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      title="Employees"
      onClose={onClose}
      width="max-w-4xl"
      footer={
        <>
          <button className="btn mr-auto" onClick={add} disabled={!list}>
            + Add employee
          </button>
          <button className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" onClick={save} disabled={!list || saving}>
            {saving ? "Saving…" : "Save"}
          </button>
        </>
      }
    >
      {!list ? (
        <Empty>Loading…</Empty>
      ) : (
        <table className="w-full text-[13px]">
          <thead className="text-[11.5px] text-muted">
            <tr className="text-left">
              <th className="pb-2 font-medium w-10" />
              <th className="pb-2 font-medium">Name</th>
              <th className="pb-2 font-medium">Role</th>
              <th className="pb-2 font-medium">Department</th>
              <th className="pb-2 font-medium w-28">Code</th>
              <th className="pb-2 w-10" />
            </tr>
          </thead>
          <tbody>
            {list.map((e, i) => (
              <tr key={e.id}>
                <td className="py-1.5 pr-2">
                  <Avatar name={e.name || "?"} size={30} />
                </td>
                <td className="py-1.5 pr-2">
                  <input className="input w-full" value={e.name} maxLength={40} placeholder="Full name" onChange={(ev) => set(i, "name", ev.target.value)} />
                </td>
                <td className="py-1.5 pr-2">
                  <input className="input w-full" value={e.role} maxLength={40} onChange={(ev) => set(i, "role", ev.target.value)} />
                </td>
                <td className="py-1.5 pr-2">
                  <input className="input w-full" value={e.department} maxLength={40} onChange={(ev) => set(i, "department", ev.target.value)} />
                </td>
                <td className="py-1.5 pr-2">
                  <input className="input w-full font-mono" value={e.code} maxLength={16} onChange={(ev) => set(i, "code", ev.target.value)} />
                </td>
                <td className="py-1.5">
                  <button className="btn btn-sm btn-ghost" onClick={() => setList((l) => l.filter((_, j) => j !== i))} aria-label={`Remove ${e.name}`}>
                    <IconTrash size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="text-[12px] text-muted mt-3">Demo names. A person is identified as the employee assigned to the workstation they sit at.</p>
    </Modal>
  );
}
