import React, { useState, useEffect } from 'react';
import './SignatureManager.css';

const SignatureManager = ({ userEmail, onUpdate }) => {
  const [signatures, setSignatures] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(null);
  const [newSignature, setNewSignature] = useState({
    name: '',
    content: '',
    html_content: '',
    is_html: false
  });
  const [showAddForm, setShowAddForm] = useState(false);

  useEffect(() => {
    fetchSignatures();
  }, []);

  const fetchSignatures = async () => {
    try {
      console.log('[📝 SignatureUI] signature list request started');
      const response = await fetch('http://localhost:5001/api/signatures', {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success) {
        console.log(`[📝 SignatureUI] loaded ${data.signatures.length} signatures`);
        setSignatures(data.signatures);
      } else {
        console.error('[📝 SignatureUI] failed to load signatures:', data.error);
      }
    } catch (error) {
      console.error('[📝 SignatureUI] signature load error:', error);
    } finally {
      setLoading(false);
    }
  };

  const addSignature = async () => {
    if (!newSignature.name.trim() || !newSignature.content.trim()) {
      alert('Please enter a signature name and content.');
      return;
    }

    try {
      const response = await fetch('http://localhost:5001/api/signatures', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify(newSignature)
      });

      const data = await response.json();
      
      if (data.success) {
        setSignatures([...signatures, data.signature]);
        setNewSignature({
          name: '',
          content: '',
          html_content: '',
          is_html: false
        });
        setShowAddForm(false);
        if (onUpdate) onUpdate();
      } else {
        alert('Failed to add signature: ' + data.error);
      }
    } catch (error) {
      console.error('Signature add error:', error);
      alert('An error occurred while adding the signature.');
    }
  };

  const updateSignature = async (id, updatedData) => {
    try {
      const response = await fetch(`http://localhost:5001/api/signatures/${id}`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify(updatedData)
      });

      const data = await response.json();
      
      if (data.success) {
        setSignatures(signatures.map(sig => 
          sig.id === id ? { ...sig, ...updatedData } : sig
        ));
        setEditing(null);
        if (onUpdate) onUpdate();
      } else {
        alert('Failed to update signature: ' + data.error);
      }
    } catch (error) {
      console.error('Signature update error:', error);
      alert('An error occurred while updating the signature.');
    }
  };

  const deleteSignature = async (id) => {
    if (!confirm('Delete this signature?')) {
      return;
    }

    try {
      const response = await fetch(`http://localhost:5001/api/signatures/${id}`, {
        method: 'DELETE',
        credentials: 'include'
      });

      const data = await response.json();
      
      if (data.success) {
        setSignatures(signatures.filter(sig => sig.id !== id));
        if (onUpdate) onUpdate();
      } else {
        alert('Failed to delete signature: ' + data.error);
      }
    } catch (error) {
      console.error('Signature delete error:', error);
      alert('An error occurred while deleting the signature.');
    }
  };

  if (loading) {
    return <div className="signature-manager-loading">Loading signatures...</div>;
  }

  return (
    <div className="signature-manager">
      <div className="signature-list">
        {signatures.map(signature => (
          <div key={signature.id} className="signature-item">
            {editing === signature.id ? (
              <div className="signature-edit-form">
                <input
                  type="text"
                  value={signature.name}
                  onChange={(e) => setSignatures(signatures.map(sig => 
                    sig.id === signature.id ? { ...sig, name: e.target.value } : sig
                  ))}
                  placeholder="Signature name"
                />
                <textarea
                  value={signature.content}
                  onChange={(e) => setSignatures(signatures.map(sig => 
                    sig.id === signature.id ? { ...sig, content: e.target.value } : sig
                  ))}
                  placeholder="Signature content"
                  rows="4"
                />
                <div className="signature-actions">
                  <button
                    onClick={() => updateSignature(signature.id, {
                      name: signature.name,
                      content: signature.content
                    })}
                    className="btn-save"
                  >
                    Save
                  </button>
                  <button
                    onClick={() => setEditing(null)}
                    className="btn-cancel"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="signature-display">
                <div className="signature-header">
                  <h4>{signature.name}</h4>
                  <div className="signature-actions">
                    <button
                      onClick={() => setEditing(signature.id)}
                      className="btn-edit"
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => deleteSignature(signature.id)}
                      className="btn-delete"
                    >
                      Delete
                    </button>
                  </div>
                </div>
                <div className="signature-content">
                  <pre>{signature.content}</pre>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {showAddForm ? (
        <div className="signature-add-form">
          <h4>Add new signature</h4>
          <input
            type="text"
            value={newSignature.name}
            onChange={(e) => setNewSignature({ ...newSignature, name: e.target.value })}
            placeholder="Signature name"
          />
          <textarea
            value={newSignature.content}
            onChange={(e) => setNewSignature({ ...newSignature, content: e.target.value })}
            placeholder="Signature content"
            rows="4"
          />
          <div className="signature-actions">
            <button onClick={addSignature} className="btn-save">
              Add
            </button>
            <button
              onClick={() => {
                setShowAddForm(false);
                setNewSignature({
                  name: '',
                  content: '',
                  html_content: '',
                  is_html: false
                });
              }}
              className="btn-cancel"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button
          onClick={() => setShowAddForm(true)}
          className="btn-add-signature"
        >
          + Add new signature
        </button>
      )}
    </div>
  );
};

export default SignatureManager;