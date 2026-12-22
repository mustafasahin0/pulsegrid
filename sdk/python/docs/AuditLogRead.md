# AuditLogRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**actor_user_id** | **int** |  | [optional] 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**ip_address** | **str** |  | [optional] 
**metadata** | **Dict[str, object]** |  | [optional] 
**org_id** | **int** |  | 
**resource_id** | **str** |  | [optional] 
**resource_type** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.audit_log_read import AuditLogRead

# TODO update the JSON string below
json = "{}"
# create an instance of AuditLogRead from a JSON string
audit_log_read_instance = AuditLogRead.from_json(json)
# print the JSON string representation of the object
print(AuditLogRead.to_json())

# convert the object into a dict
audit_log_read_dict = audit_log_read_instance.to_dict()
# create an instance of AuditLogRead from a dict
audit_log_read_from_dict = AuditLogRead.from_dict(audit_log_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


