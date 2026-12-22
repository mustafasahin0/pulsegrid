# IncidentRoleAssignRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**role** | **str** |  | 
**user_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_role_assign_request import IncidentRoleAssignRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentRoleAssignRequest from a JSON string
incident_role_assign_request_instance = IncidentRoleAssignRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentRoleAssignRequest.to_json())

# convert the object into a dict
incident_role_assign_request_dict = incident_role_assign_request_instance.to_dict()
# create an instance of IncidentRoleAssignRequest from a dict
incident_role_assign_request_from_dict = IncidentRoleAssignRequest.from_dict(incident_role_assign_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


