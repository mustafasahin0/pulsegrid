# IncidentRoleRead

One role assignment, with the assignee's display fields joined in (built manually in the router — not pure ORM mode).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assigned_at** | **datetime** |  | 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**role** | **str** |  | 
**user_email** | **str** |  | 
**user_id** | **int** |  | 
**user_name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_role_read import IncidentRoleRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentRoleRead from a JSON string
incident_role_read_instance = IncidentRoleRead.from_json(json)
# print the JSON string representation of the object
print(IncidentRoleRead.to_json())

# convert the object into a dict
incident_role_read_dict = incident_role_read_instance.to_dict()
# create an instance of IncidentRoleRead from a dict
incident_role_read_from_dict = IncidentRoleRead.from_dict(incident_role_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


