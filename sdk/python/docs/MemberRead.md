# MemberRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**email** | **str** |  | 
**full_name** | **str** |  | 
**id** | **int** |  | 
**joined_at** | **datetime** |  | [optional] 
**role** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.member_read import MemberRead

# TODO update the JSON string below
json = "{}"
# create an instance of MemberRead from a JSON string
member_read_instance = MemberRead.from_json(json)
# print the JSON string representation of the object
print(MemberRead.to_json())

# convert the object into a dict
member_read_dict = member_read_instance.to_dict()
# create an instance of MemberRead from a dict
member_read_from_dict = MemberRead.from_dict(member_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


