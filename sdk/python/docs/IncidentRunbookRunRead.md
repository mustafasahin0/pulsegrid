# IncidentRunbookRunRead

One runbook run on an incident, with the runbook's live step list.  ``completed_steps`` are indices into ``steps``; the router validates them against the runbook's current step count on every write.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completed_at** | **datetime** |  | 
**completed_steps** | **List[int]** |  | 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**runbook_id** | **int** |  | 
**runbook_name** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**steps** | [**List[RunbookStep]**](RunbookStep.md) |  | 

## Example

```python
from pulsegrid_sdk.models.incident_runbook_run_read import IncidentRunbookRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentRunbookRunRead from a JSON string
incident_runbook_run_read_instance = IncidentRunbookRunRead.from_json(json)
# print the JSON string representation of the object
print(IncidentRunbookRunRead.to_json())

# convert the object into a dict
incident_runbook_run_read_dict = incident_runbook_run_read_instance.to_dict()
# create an instance of IncidentRunbookRunRead from a dict
incident_runbook_run_read_from_dict = IncidentRunbookRunRead.from_dict(incident_runbook_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


