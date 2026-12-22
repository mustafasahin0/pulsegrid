# IncidentRunbookRunPatchRequest

Check off / uncheck steps or flip the run's status.  Indices are validated against the runbook's current step count by the router (out of range → 422). Completing every step auto-flips the run to ``completed`` and stamps ``completed_at``.  Neither field can be cleared with null: both map to ``NOT NULL`` columns (``completed_steps_json`` and ``status``, ``models.py``) and neither is clearable by design. An explicit null is therefore a client error (422), not a silent 200 no-op — ``update_incident_runbook_run`` skips ``is not None`` fields, so without this guard the null would be ignored while still being audited as changed and returned as a success (#166). An empty ``completed_steps`` list is still valid and clears the checklist.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completed_steps** | **List[int]** |  | [optional] 
**status** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.incident_runbook_run_patch_request import IncidentRunbookRunPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentRunbookRunPatchRequest from a JSON string
incident_runbook_run_patch_request_instance = IncidentRunbookRunPatchRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentRunbookRunPatchRequest.to_json())

# convert the object into a dict
incident_runbook_run_patch_request_dict = incident_runbook_run_patch_request_instance.to_dict()
# create an instance of IncidentRunbookRunPatchRequest from a dict
incident_runbook_run_patch_request_from_dict = IncidentRunbookRunPatchRequest.from_dict(incident_runbook_run_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


